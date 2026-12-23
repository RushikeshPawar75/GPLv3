import asyncio
import re
import secrets
import webbrowser
from pathlib import Path

from fastapi import Depends, FastAPI, Header, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, field_validator, model_validator

from . import cleanup, folders, gitrefs, inventory, runner, system
from .catalog import APPS, FRAPPE, VERSIONS
from .installer import Installer
from .jobs import Job
from .prepare import Preparer, status as setup_status

DIST = Path(__file__).resolve().parents[2] / "frontend" / "dist"


class CustomApp(BaseModel):
    url: str = Field(pattern=gitrefs.URL)
    branch: str = Field(pattern=gitrefs.REF)


class Folder(BaseModel):
    path: str


class Repository(BaseModel):
    url: str


class Scan(BaseModel):
    extra_folders: list[str] = []


class Cleanup(BaseModel):
    ids: list[str]
    confirm: str
    extra_folders: list[str] = []


class Prepare(BaseModel):
    # Quotes and backslashes are refused because the value is placed in a database command.
    db_password: str = Field(default="", pattern=r"^[^'\\\r\n]*$")


class DatabaseLogin(BaseModel):
    user: str
    password: str
    extra_folders: list[str] = []


class Config(BaseModel):
    """Passwords are held in memory for the installation and are never saved or logged."""

    version: str
    bench_name: str = Field(pattern=r"^[A-Za-z0-9_-]+$")
    bench_path: str = Field(pattern=r"^[/~]")
    backup_path: str = Field(pattern=r"^[/~]")
    files_path: str = Field(pattern=r"^[/~]")
    apps: list[str]
    refs: dict[str, str]
    custom_apps: list[CustomApp]
    site_name: str = Field(pattern=r"^[a-z0-9]([a-z0-9.-]*[a-z0-9])?$")
    data_mode: str = Field(pattern=r"^(auto|manual)$")
    company_name: str = ""
    admin_password: str = Field(min_length=1)
    db_user: str = Field(pattern=r"^[A-Za-z0-9_.-]+$")
    db_password: str = Field(min_length=1)

    @field_validator("version")
    @classmethod
    def known_version(cls, value):
        if value not in {v["id"] for v in VERSIONS}:
            raise ValueError("Unknown version")
        return value

    @model_validator(mode="after")
    def consistent(self):
        known = {a["id"]: a for a in APPS}
        if not set(self.apps) <= set(known):
            raise ValueError("Unknown app")
        for name in self.apps:
            if not set(known[name]["requires"]) <= set(self.apps):
                raise ValueError(f"{known[name]['name']} needs another app that is not selected")
        for name in ["frappe", *self.apps]:
            if not re.match(gitrefs.REF, self.refs.get(name, "")):
                raise ValueError(f"Choose a branch or release for {name}")
        if self.data_mode == "auto":
            if not self.company_name.strip():
                raise ValueError("Company name is required")
            if "erpnext" not in self.apps:
                raise ValueError("Demo data needs ERPNext")
        return self


def create_app(token=None, installer=Installer):
    token = token or secrets.token_urlsafe(24)
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])
    app.state.token = token
    app.state.job = None
    app.state.setup = None

    def valid(value):
        return secrets.compare_digest((value or "").encode(), token.encode())

    def auth(x_token: str = Header(default="")):
        if not valid(x_token):
            raise HTTPException(401, "Invalid token")

    def job_or_404():
        if not app.state.job:
            raise HTTPException(404, "No job")
        return app.state.job

    @app.get("/api/catalog", dependencies=[Depends(auth)])
    def catalog():
        return {"versions": VERSIONS, "frappe": FRAPPE, "apps": APPS, "home": str(Path.home())}

    def checked(action, value):
        try:
            return action(value)
        except ValueError as error:
            raise HTTPException(400, str(error))

    def scan_roots(extra):
        return [str(Path.home()), "/opt", "/srv", *[e for e in extra if e.startswith(("/", "~"))]]

    # Plain functions run in a worker thread, so slow measurements do not block progress updates.
    @app.get("/api/system", dependencies=[Depends(auth)])
    def system_snapshot():
        return system.snapshot()

    @app.post("/api/scan", dependencies=[Depends(auth)])
    def scan(request: Scan):
        result = inventory.scan(scan_roots(request.extra_folders))
        inventory.save(result)
        return result

    @app.get("/api/scan", dependencies=[Depends(auth)])
    def saved_scan():
        return inventory.load_saved()

    def cleanup_args(extra):
        return inventory.find_benches(scan_roots(extra)), inventory.running_folders(), Path.home()

    @app.post("/api/cleanup/scan", dependencies=[Depends(auth)])
    def cleanup_scan(request: Scan):
        return cleanup.plan(*cleanup_args(request.extra_folders))

    @app.post("/api/cleanup", dependencies=[Depends(auth)])
    def clean(request: Cleanup):
        if request.confirm != "DELETE":
            raise HTTPException(400, "Type DELETE to confirm")
        return cleanup.clean(request.ids, *cleanup_args(request.extra_folders))

    @app.post("/api/databases", dependencies=[Depends(auth)])
    def databases(login: DatabaseLogin):
        version, rows = checked(lambda _: inventory.query_databases(login.user, login.password), None)
        # Benches are read again here so a stale list cannot mark a used database as orphaned.
        benches = [{"name": b.name, "sites": inventory.site_databases(b)}
                   for b in inventory.find_benches(scan_roots(login.extra_folders))]
        return {"version": version, "databases": inventory.classify(rows, benches)}

    @app.get("/api/folders", dependencies=[Depends(auth)])
    def list_folders(path: str):
        return checked(folders.suggest, path)

    @app.post("/api/folders", dependencies=[Depends(auth)])
    def create_folder(folder: Folder):
        return checked(folders.create, folder.path)

    @app.post("/api/refs", dependencies=[Depends(auth)])
    def refs(repository: Repository):
        return checked(gitrefs.read_refs, repository.url)

    @app.get("/api/job", dependencies=[Depends(auth)])
    async def current():
        return app.state.job.snapshot() if app.state.job else None

    @app.post("/api/job", dependencies=[Depends(auth)])
    async def start(config: Config):
        if app.state.job and app.state.job.status == "running":
            raise HTTPException(409, "An installation is already running")
        if app.state.setup and app.state.setup.status == "running":
            raise HTTPException(409, "Wait for the system setup to finish")
        values = config.model_dump()
        app.state.job = Job(installer(values).steps(), [values["admin_password"], values["db_password"]])
        app.state.job.start()
        return app.state.job.snapshot()

    @app.get("/api/prepare", dependencies=[Depends(auth)])
    async def prepare_status():
        result = await asyncio.to_thread(setup_status)
        result["job"] = app.state.setup.snapshot() if app.state.setup else None
        return result

    @app.post("/api/prepare", dependencies=[Depends(auth)])
    async def prepare(request: Prepare):
        if any(j and j.status == "running" for j in (app.state.job, app.state.setup)):
            raise HTTPException(409, "Another installation is running")
        preparer = Preparer(request.db_password)
        app.state.setup = Job(preparer.steps(), [request.db_password])
        app.state.setup.start()
        return app.state.setup.snapshot()

    @app.post("/api/prepare/{action}", dependencies=[Depends(auth)])
    async def prepare_action(action: str):
        if not app.state.setup or action not in ("cancel", "retry"):
            raise HTTPException(404, "Nothing to do")
        getattr(app.state.setup, action)()
        return app.state.setup.snapshot()

    class BenchPath(BaseModel):
        path: str
        extra_folders: list[str] = []

    def known_bench(path, extra):
        job = app.state.job
        if job and job.result.get("bench") == path:
            return path
        if path in {str(b) for b in inventory.find_benches(scan_roots(extra))}:
            return path
        raise HTTPException(400, "Unknown bench")

    @app.get("/api/benches/started", dependencies=[Depends(auth)])
    def started():
        return runner.started()

    @app.post("/api/benches/start", dependencies=[Depends(auth)])
    def start_bench(bench: BenchPath):
        path = known_bench(bench.path, bench.extra_folders)
        if inventory.is_running(Path(path), inventory.running_folders()) and path not in runner.started():
            raise HTTPException(409, "This bench is already running outside BenchCraft")
        runner.start(path)
        return runner.started()

    @app.post("/api/benches/stop", dependencies=[Depends(auth)])
    def stop_bench(bench: BenchPath):
        runner.stop(bench.path)
        return runner.started()

    @app.post("/api/open", dependencies=[Depends(auth)])
    def open_site():
        job = app.state.job
        if not job or not job.result.get("url"):
            raise HTTPException(404, "No site to open")
        webbrowser.open(job.result["url"])
        return {}

    @app.post("/api/job/cancel", dependencies=[Depends(auth)])
    async def cancel():
        job_or_404().cancel()
        return app.state.job.snapshot()

    @app.post("/api/job/retry", dependencies=[Depends(auth)])
    async def retry():
        job_or_404().retry()
        return app.state.job.snapshot()

    @app.websocket("/api/job/stream")
    async def stream(socket: WebSocket):
        await socket.accept()
        try:
            # The token is sent as the first message so it stays out of URLs and logs.
            if not valid(await asyncio.wait_for(socket.receive_text(), 5)):
                await socket.close(code=1008)
                return
            while app.state.job:
                snapshot = app.state.job.snapshot()
                await socket.send_json(snapshot)
                if snapshot["status"] != "running":
                    break
                await asyncio.sleep(0.3)
            await socket.close()
        except (WebSocketDisconnect, asyncio.TimeoutError):
            pass

    if DIST.is_dir():
        app.mount("/", StaticFiles(directory=DIST, html=True))
    return app

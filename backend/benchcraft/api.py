import asyncio
import re
import shutil
import subprocess
import sys
import secrets
import threading
import webbrowser
from pathlib import Path

from fastapi import Depends, FastAPI, Header, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, field_validator, model_validator

from . import backupfiles, backups, cleanup, fixes, folders, gitrefs, history, inventory, monitor, perf, removal, runner, settings, system
from .catalog import APPS, FRAPPE, VERSIONS
from .installer import Installer
from .jobs import Job
from .prepare import Preparer, status as setup_status
from .restore import Restorer, bench_apps, frappe_version, space_needed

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


class BenchPath(BaseModel):
    path: str
    extra_folders: list[str] = []


class DropSite(BaseModel):
    path: str
    site: str
    confirm: str
    backup: bool = True
    user: str = "root"
    password: str = ""
    extra_folders: list[str] = []


class DeleteFiles(BaseModel):
    ids: list[str]
    confirm: str
    extra_folders: list[str] = []


class NewSite(BaseModel):
    path: str
    site: str
    admin_password: str = Field(min_length=1)
    user: str = Field(pattern=r"^[A-Za-z0-9_.-]+$")
    password: str = Field(min_length=1)
    files: list[str] = []  # ids of the backup files to restore; none makes an empty site
    apps: list[str] = []
    quiet: bool = True
    use: bool = True  # make it the site the bench serves
    extra_folders: list[str] = []


class Drop(BaseModel):
    names: list[str]
    confirm: str
    user: str
    password: str
    extra_folders: list[str] = []


class RemoveBench(BaseModel):
    path: str
    confirm: str
    backup: bool = True
    user: str = "root"
    password: str = ""
    extra_folders: list[str] = []


class Stop(BaseModel):
    ids: list[str]
    force: bool = False
    confirm: bool
    extra_folders: list[str] = []


class Service(BaseModel):
    name: str


class WorkMode(BaseModel):
    ids: list[str] = Field(max_length=200)


class Schedule(BaseModel):
    time: str
    keep_daily: int
    keep_weekly: int
    copy_to: str = ""
    benches: dict[str, str]
    extra_folders: list[str] = []


class Restore(BaseModel):
    path: str
    user: str
    password: str
    extra_folders: list[str] = []


class LogText(BaseModel):
    text: str = Field(max_length=5_000_000)


class Settings(BaseModel):
    theme: str = Field(pattern=r"^(light|dark)$")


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


def notify(message):
    """A desktop notification, for work that finishes while the user is doing something else."""
    if shutil.which("notify-send"):
        subprocess.Popen(["notify-send", "--app-name=BenchCraft", "--icon=benchcraft", "BenchCraft", message],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def create_app(token=None, installer=Installer):
    token = token or secrets.token_urlsafe(24)
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])
    app.state.token = token
    app.state.job = None
    app.state.setup = None
    app.state.installer = None
    app.state.restore = None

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
        result = cleanup.clean(request.ids, *cleanup_args(request.extra_folders))
        inventory.forget()
        return result

    def all_benches(extra):
        return inventory.find_benches(scan_roots(extra))

    def running_now():
        return inventory.running_folders() + runner.started()

    def chosen_bench(path, extra):
        for bench in all_benches(extra):
            if str(bench) == path:
                return bench
        raise HTTPException(400, "Unknown bench")

    @app.post("/api/databases/drop", dependencies=[Depends(auth)])
    def drop(request: Drop):
        if request.confirm != "DELETE":
            raise HTTPException(400, "Type DELETE to confirm")
        return checked(lambda _: removal.drop_databases(
            request.names, request.user, request.password, all_benches(request.extra_folders)), None)

    @app.post("/api/benches/check", dependencies=[Depends(auth)])
    def check_bench(bench: BenchPath):
        chosen = chosen_bench(bench.path, bench.extra_folders)
        return {"sites": inventory.site_databases(chosen), "unsaved": removal.unsaved_work(chosen)}

    removal_state = {}
    removal_lock = threading.Lock()

    @app.get("/api/benches/removal", dependencies=[Depends(auth)])
    def removal_status():
        return removal_state or None

    def in_background(name, path, backup, action):
        """Run a removal outside the request, so the app can be used while it works."""
        restoring = app.state.restore
        if restoring and restoring.status == "running" and restoring.bench == path:
            raise HTTPException(409, "Wait for the restore in this bench to finish")
        with removal_lock:
            if removal_state.get("status") == "running":
                raise HTTPException(409, f"Wait until {removal_state['name']} has been removed")
            previous = dict(removal_state)
            removal_state.clear()
            removal_state.update(name=name, path=path, backup=backup, status="running", percent=0, step="Checking")
        ready, refused = threading.Event(), []

        def progress(percent, text):
            removal_state.update(percent=percent, step=text)
            ready.set()

        def work():
            try:
                result = action(progress)
                removal_state.update(status="done", percent=100, step="Finished", result=result)
                notify(f"{name} was removed")
            except Exception as error:  # the screen must always learn how it ended
                if not ready.is_set():
                    refused.append(error)  # nothing has been changed yet, so the dialog reports it
                    removal_state.clear()
                    removal_state.update(previous)
                else:
                    removal_state.update(status="failed", error=str(error) or type(error).__name__)
                    notify(f"{name} could not be removed")
            finally:
                inventory.forget()
                ready.set()

        # Not a daemon thread: closing the window lets a removal finish instead of cutting it short.
        threading.Thread(target=work).start()
        ready.wait()
        if refused:
            raise HTTPException(400, str(refused[0]))
        return removal_state

    @app.post("/api/benches/remove", dependencies=[Depends(auth)])
    def remove(request: RemoveBench):
        chosen = chosen_bench(request.path, request.extra_folders)
        benches, running = all_benches(request.extra_folders), running_now()
        return in_background(chosen.name, str(chosen), request.backup, lambda progress: removal.remove_bench(
            chosen, request.confirm, request.user, request.password, benches, running, request.backup, progress))

    @app.post("/api/sites/drop", dependencies=[Depends(auth)])
    def drop_site(request: DropSite):
        chosen = chosen_bench(request.path, request.extra_folders)
        benches, running = all_benches(request.extra_folders), running_now()
        return in_background(request.site, str(chosen), request.backup, lambda progress: removal.drop_site(
            chosen, request.site, request.confirm, request.user, request.password, benches, running,
            request.backup, progress))

    def backup_roots(extra):
        return scan_roots(extra)

    @app.post("/api/backupfiles", dependencies=[Depends(auth)])
    def backup_files(request: Scan):
        return {"sets": backupfiles.find(backup_roots(request.extra_folders)), "free": shutil.disk_usage(Path.home()).free}

    @app.post("/api/backupfiles/delete", dependencies=[Depends(auth)])
    def delete_backup_files(request: DeleteFiles):
        if request.confirm != "DELETE":
            raise HTTPException(400, "Type DELETE to confirm")
        files = checked(lambda _: backupfiles.lookup(backup_roots(request.extra_folders), request.ids), None)
        restoring = app.state.restore
        if restoring and restoring.status == "running" and restoring.sources & {f["path"] for f in files}:
            raise HTTPException(409, "A selected file is being restored")
        name = files[0]["name"] if len(files) == 1 else f"{len(files)} files"
        return in_background(name, "", False, lambda progress: backupfiles.delete(files, progress))

    @app.post("/api/restore/info", dependencies=[Depends(auth)])
    def restore_info(bench: BenchPath):
        chosen = chosen_bench(bench.path, bench.extra_folders)
        return {"version": frappe_version(chosen), "apps": bench_apps(chosen), "free": shutil.disk_usage(chosen).free}

    @app.get("/api/restore", dependencies=[Depends(auth)])
    async def restoring_now():
        job = app.state.restore
        return {**job.snapshot(), "name": job.name} if job else None

    @app.post("/api/restore", dependencies=[Depends(auth)])
    async def new_site(request: NewSite):
        if any(j and j.status == "running" for j in (app.state.restore, app.state.job, app.state.setup)):
            raise HTTPException(409, "Wait for the running installation or restore to finish")

        def prepare():
            chosen = chosen_bench(request.path, request.extra_folders)
            if removal_state.get("status") == "running" and removal_state["path"] == str(chosen):
                raise ValueError("Wait for the removal in this bench to finish")
            found = backupfiles.lookup(backup_roots(request.extra_folders), request.files) if request.files else []
            files = {f["kind"]: f for f in found}
            if len(files) != len(found) or (found and "database" not in files):
                raise ValueError("Choose one database backup, and at most one file of each other kind")
            return Restorer(chosen, request.site, request.admin_password, request.user, request.password, files,
                            request.apps, request.quiet, request.use)

        try:
            restorer = await asyncio.to_thread(prepare)
        except ValueError as error:
            raise HTTPException(400, str(error))
        save = history.record("restore", f"{request.site} in {restorer.bench.name}")

        def finished(job):
            save(job)
            inventory.forget()
            if job.status != "cancelled":
                notify(f"{request.site} is ready" if job.status == "done" else f"{request.site} could not be created")

        job = Job(restorer.steps(), [request.admin_password, request.password], finished)
        job.name, job.bench = request.site, str(restorer.bench)
        job.sources = {f["path"] for f in restorer.files.values()}
        app.state.restore = job
        job.start()
        return {**job.snapshot(), "name": job.name}

    @app.post("/api/restore/{action}", dependencies=[Depends(auth)])
    async def restore_action(action: str):
        job = app.state.restore
        if not job or action not in ("cancel", "retry", "close"):
            raise HTTPException(404, "Nothing to do")
        if action == "close":
            if job.status == "running":
                raise HTTPException(409, "It is still running")
            app.state.restore = None
            return None
        getattr(job, action)()
        return {**job.snapshot(), "name": job.name}

    @app.get("/api/settings", dependencies=[Depends(auth)])
    def read_settings():
        return settings.load()

    @app.post("/api/settings", dependencies=[Depends(auth)])
    def write_settings(values: Settings):
        settings.save({**settings.load(), **values.model_dump()})
        return {}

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
        fresh, previous = installer(values), app.state.installer
        # After a failed attempt, the unfinished bench is ours to rebuild even if settings changed.
        if (previous and app.state.job.status in ("failed", "cancelled")
                and getattr(previous, "bench", 0) == getattr(fresh, "bench", 1)):
            fresh.created_bench = previous.created_bench
        app.state.installer = fresh
        app.state.job = Job(fresh.steps(), [values["admin_password"], values["db_password"]],
                            history.record("install", f"{values['site_name']} ({values['version']})"))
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
        app.state.setup = Job(preparer.steps(), [request.db_password], history.record("setup", "System setup"))
        app.state.setup.start()
        return app.state.setup.snapshot()

    @app.post("/api/prepare/{action}", dependencies=[Depends(auth)])
    async def prepare_action(action: str):
        if not app.state.setup or action not in ("cancel", "retry"):
            raise HTTPException(404, "Nothing to do")
        getattr(app.state.setup, action)()
        return app.state.setup.snapshot()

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

    @app.post("/api/benches/live", dependencies=[Depends(auth)])
    def live_benches(request: Scan):
        return inventory.live(saved_benches(request.extra_folders))

    @app.post("/api/benches/start", dependencies=[Depends(auth)])
    def start_bench(bench: BenchPath):
        path = known_bench(bench.path, bench.extra_folders)
        # Another program in the folder does not stop the bench from starting; its own web server does.
        if inventory.live([path])[path]["web"] and path not in runner.started():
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

    def action(function):
        try:
            return function()
        except ValueError as error:
            raise HTTPException(400, str(error))

    def saved_benches(extra=()):
        saved = inventory.load_saved()
        found = [Path(b["path"]) for b in saved["benches"]] if saved else all_benches(list(extra))
        return [b for b in found if b.is_dir()]

    @app.post("/api/performance", dependencies=[Depends(auth)])
    def performance(request: Scan):
        return {**perf.listing(saved_benches(request.extra_folders)), "work_mode": settings.load().get("work_mode", [])}

    @app.post("/api/performance/stop", dependencies=[Depends(auth)])
    def performance_stop(request: Stop):
        if not request.confirm:
            raise HTTPException(400, "Confirm first")
        return action(lambda: perf.stop(request.ids, saved_benches(request.extra_folders), request.force))

    @app.post("/api/performance/start", dependencies=[Depends(auth)])
    def performance_start(service: Service):
        action(lambda: perf.start_service(service.name))
        return {}

    @app.post("/api/performance/work-mode", dependencies=[Depends(auth)])
    def work_mode(request: WorkMode):
        settings.save({**settings.load(), "work_mode": request.ids})
        return {}

    @app.post("/api/backups", dependencies=[Depends(auth)])
    def backup_overview(request: Scan):
        return action(lambda: backups.overview(saved_benches(request.extra_folders)))

    def schedule_values(request):
        values = request.model_dump(exclude={"extra_folders"})
        backups.validate(values, saved_benches(request.extra_folders))
        return values

    @app.post("/api/backups/preview", dependencies=[Depends(auth)])
    def backup_preview(request: Schedule):
        return action(lambda: backups.preview(schedule_values(request), saved_benches(request.extra_folders)))

    @app.post("/api/backups/apply", dependencies=[Depends(auth)])
    def backup_apply(request: Schedule):
        return action(lambda: backups.apply(schedule_values(request), saved_benches(request.extra_folders)))

    @app.post("/api/backups/restore-jobs", dependencies=[Depends(auth)])
    def backup_restore_jobs():
        return action(backups.restore)

    @app.post("/api/backups/run", dependencies=[Depends(auth)])
    def backup_now(bench: BenchPath):
        path = str(chosen_bench(bench.path, bench.extra_folders))
        # A separate program, so the backup carries on if BenchCraft is closed.
        subprocess.Popen([sys.executable, "-m", "benchcraft.backups", path], cwd=Path(__file__).resolve().parents[1],
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         start_new_session=True)
        return {}

    @app.post("/api/backups/test", dependencies=[Depends(auth)])
    def backup_test(request: Restore):
        path = chosen_bench(request.path, request.extra_folders)
        return action(lambda: backups.test_restore(path, request.user, request.password))

    @app.get("/api/fixes", dependencies=[Depends(auth)])
    def fix_status():
        return fixes.status()

    @app.post("/api/fixes/remember", dependencies=[Depends(auth)])
    def fix_remember():
        fixes.remember()
        return fixes.status()

    @app.post("/api/fixes/swap", dependencies=[Depends(auth)])
    def fix_swap():
        action(fixes.add_swap)
        return fixes.status()

    @app.post("/api/fixes/mariadb", dependencies=[Depends(auth)])
    def fix_mariadb():
        return action(fixes.restart_mariadb)

    @app.get("/api/history", dependencies=[Depends(auth)])
    def past():
        return history.listing()

    @app.get("/api/history/{id}", dependencies=[Depends(auth)])
    def past_log(id: str):
        return checked(history.read, id)

    @app.post("/api/logs/save", dependencies=[Depends(auth)])
    def save_log(log: LogText):
        return {"path": history.export(log.text)}

    @app.post("/api/benches/log", dependencies=[Depends(auth)])
    def bench_log(bench: BenchPath):
        return {"text": runner.read_log(known_bench(bench.path, bench.extra_folders))}

    @app.get("/api/metrics", dependencies=[Depends(auth)])
    def metrics():
        monitor.start()
        return monitor.history()

    @app.post("/api/benches/health", dependencies=[Depends(auth)])
    def bench_health(request: Scan):
        saved = inventory.load_saved()
        benches = [b["path"] for b in saved["benches"]] if saved else all_benches(request.extra_folders)
        return monitor.health([b for b in benches if Path(b).is_dir()])

    if DIST.is_dir():
        app.mount("/", StaticFiles(directory=DIST, html=True))
    return app

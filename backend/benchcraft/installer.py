"""The real installation: bench, apps, site and demo data."""

import asyncio
import json
import os
import shutil
import socket
import subprocess
from pathlib import Path

from .catalog import APPS, TOOLCHAINS
from .downloads import TOOLS, node_folder
from .inventory import query_databases
from .jobs import StepError, stop_group

NEEDED_GB = 6
# Runs a Frappe command with arguments taken from the environment, so that
# passwords do not show up in the system's process list.
FRAPPE = ("import json,os,sys; sys.argv=['bench_helper','frappe',*json.loads(os.environ.pop('BC_ARGS'))]; "
          "from frappe.utils.bench_helper import main; main()")
SEED = Path(__file__).with_name("seed.py")


def clean_env(node=None, **extra):
    env = {k: v for k, v in os.environ.items() if k not in ("PYTHONPATH", "VIRTUAL_ENV", "PYTHONHOME")}
    paths = [str(Path.home() / ".local" / "bin"), env.get("PATH", "")]
    # Apps opened from the menu do not load nvm, so add its newest Node here.
    nvm = sorted((Path.home() / ".nvm" / "versions" / "node").glob("v*/bin"),
                 key=lambda p: [int(n) for n in p.parent.name[1:].split(".") if n.isdigit()])
    paths += [str(p) for p in nvm[-1:]]
    if node:  # a bench that needs its own Node.js finds it first
        paths.insert(0, str(node))
    env["PATH"] = os.pathsep.join(paths)
    return {**env, **extra}


def bench_node(bench):
    """The Node.js folder a bench was installed with, if it has its own."""
    try:
        return json.loads((Path(bench) / ".benchcraft.json").read_text()).get("node")
    except (OSError, ValueError, AttributeError):
        return None


def node_major():
    path = shutil.which("node", path=clean_env()["PATH"])
    if not path:
        return 0
    done = subprocess.run([path, "--version"], capture_output=True, text=True)
    try:
        return int(done.stdout.strip().lstrip("v").split(".")[0])
    except ValueError:
        return 0


def free_ports(count, start):
    found = []
    port = start
    while len(found) < count:
        with socket.socket() as s:
            try:
                s.bind(("127.0.0.1", port))
                found.append(port)
            except OSError:
                pass
        port += 1
    return found


class Installer:
    def __init__(self, config):
        self.c = config
        self.bench = Path(config["bench_path"]).expanduser() / config["bench_name"]
        self.site = config["site_name"]
        self.site_dir = self.bench / "sites" / self.site
        # Only things this installation created are ever removed or overwritten.
        self.created_bench = False
        self.created_site = False
        self.custom_apps = {}
        self.redis = []
        self.node = None
        self.toolchain_env = {}

    def env(self, **extra):
        return clean_env(self.node, **{**self.toolchain_env, **extra})

    def steps(self):
        steps = [("check", "Check system", self.check), ("bench", "Create bench", self.create_bench),
                 ("apps", "Download apps", self.get_apps), ("site", "Create site", self.create_site)]
        if self.c["data_mode"] == "auto":
            steps.append(("data", "Set up company and demo data", self.demo_data))
        return [(i, title, self._guard(action)) for i, title, action in steps]

    def _guard(self, action):
        async def run(job):
            try:
                await action(job)
            finally:
                await self.stop_redis()
        return run

    async def check(self, job):
        if self.c["version"] not in TOOLCHAINS:
            raise StepError("This version cannot be installed yet.")
        missing = [t for t in ("bench", "git", "node", "yarn", "redis-server", "mariadb", "uv")
                   if not shutil.which(t, path=clean_env()["PATH"])]
        if missing:
            raise StepError(f"Install these first: {', '.join(missing)}")
        if not shutil.which("wkhtmltopdf"):
            job.log("Note: wkhtmltopdf is missing, so PDF printing will not work.")
        if self.bench.exists() and not self.created_bench:
            raise StepError(f"{self.bench} already exists. Choose another bench name or folder.")
        parent = self.bench.parent
        parent.mkdir(parents=True, exist_ok=True)
        free = shutil.disk_usage(parent).free / 1024**3
        if free < NEEDED_GB:
            raise StepError(f"Only {free:.1f} GB free. At least {NEEDED_GB} GB is needed.")
        try:
            version, _ = await asyncio.to_thread(query_databases, self.c["db_user"], self.c["db_password"])
        except ValueError as error:
            raise StepError(f"{error}. Go back and check the database user and password.")
        job.log(f"MariaDB {version}, {free:.0f} GB free.")

    async def python(self, job):
        wanted = TOOLCHAINS[self.c["version"]]["python"]
        await job.run(["uv", "python", "install", wanted], env=clean_env())
        done = subprocess.run(["uv", "python", "find", wanted], capture_output=True, text=True, env=clean_env())
        if done.returncode:
            raise StepError(f"Python {wanted} is not available.")
        return done.stdout.strip()

    async def build_wheels(self, job, python):
        """Build old packages with pip, and let uv pick them up from that folder."""
        toolchain = TOOLCHAINS[self.c["version"]]
        if not toolchain.get("wheels"):
            return
        wheels = TOOLS / "wheels" / toolchain["python"]
        venv = TOOLS / "wheel-builder"
        shutil.rmtree(venv, ignore_errors=True)
        await job.run([python, "-m", "venv", str(venv)], env=self.env())
        await job.run([str(venv / "bin" / "pip"), "wheel", "--no-deps", "--disable-pip-version-check",
                       "-w", str(wheels), *toolchain["wheels"]], env=self.env())
        shutil.rmtree(venv, ignore_errors=True)
        self.toolchain_env["UV_FIND_LINKS"] = str(wheels)

    async def create_bench(self, job):
        if self.bench.exists() and self.created_bench:
            job.log("Removing the unfinished bench from the last attempt.")
            await asyncio.to_thread(shutil.rmtree, self.bench)
        python = await self.python(job)
        await self.build_wheels(job, python)
        major = TOOLCHAINS[self.c["version"]]["node"]
        # Older releases only build with the Node.js of their time; newer ones accept a newer one.
        if major < 24 or node_major() < major:
            self.node = str(await asyncio.to_thread(node_folder, job, major) / "bin")
        self.created_bench = True
        await job.run(["bench", "init", "--frappe-branch", self.c["refs"]["frappe"], "--python", python,
                       "--no-backups", str(self.bench)], cwd=self.bench.parent, env=self.env())
        packages = TOOLCHAINS[self.c["version"]].get("packages")
        if packages:
            await job.run(["uv", "pip", "install", "--python", str(self.bench / "env" / "bin" / "python"), *packages],
                          env=self.env())
        if self.node:
            (self.bench / ".benchcraft.json").write_text(json.dumps({"node": self.node}))
        # Give this bench its own ports so it can run next to others.
        cache, queue = free_ports(2, 13100)
        web, sio, watch = free_ports(3, 8100)
        path = self.bench / "sites" / "common_site_config.json"
        config = json.loads(path.read_text())
        config.update(redis_cache=f"redis://127.0.0.1:{cache}", redis_queue=f"redis://127.0.0.1:{queue}",
                      redis_socketio=f"redis://127.0.0.1:{queue}", webserver_port=web, socketio_port=sio,
                      file_watcher_port=watch)
        path.write_text(json.dumps(config, indent=1))
        await job.run(["bench", "setup", "redis"], cwd=self.bench, env=self.env())
        (self.bench / "Procfile").unlink(missing_ok=True)
        await job.run(["bench", "setup", "procfile"], cwd=self.bench, env=self.env())

    def installed(self):
        try:
            return (self.bench / "sites" / "apps.txt").read_text().split()
        except OSError:
            return []

    def ordered_apps(self):
        known = {a["id"]: a for a in APPS}
        ordered = []

        def add(name):
            if name not in ordered:
                for needed in known[name]["requires"]:
                    add(needed)
                ordered.append(name)

        for name in self.c["apps"]:
            add(name)
        return ordered

    async def get_app(self, job, url, ref):
        before = {p.name for p in (self.bench / "apps").iterdir()}
        try:
            await job.run(["bench", "get-app", url, "--branch", ref], cwd=self.bench, env=self.env())
        except BaseException:
            # A half-downloaded app would block the retry.
            for path in (self.bench / "apps").iterdir():
                if path.name not in before:
                    shutil.rmtree(path, ignore_errors=True)
            raise
        return sorted({p.name for p in (self.bench / "apps").iterdir()} - before)

    async def get_apps(self, job):
        urls = {a["id"]: a["url"] for a in APPS}
        for name in self.ordered_apps():
            if name not in self.installed():
                await self.get_app(job, urls[name], self.c["refs"][name])
        for custom in self.c["custom_apps"]:
            if custom["url"] not in self.custom_apps:
                self.custom_apps[custom["url"]] = await self.get_app(job, custom["url"], custom["branch"])

    async def start_redis(self, job):
        for name in ("redis_cache", "redis_queue"):
            process = await asyncio.create_subprocess_exec(
                "redis-server", str(self.bench / "config" / f"{name}.conf"), cwd=self.bench,
                stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL, start_new_session=True)
            self.redis.append(process)
        await asyncio.sleep(1)
        if any(p.returncode is not None for p in self.redis):
            raise StepError("Redis did not start for this bench.")

    async def stop_redis(self):
        for process in self.redis:
            stop_group(process.pid)
        # Wait until the ports are free again, or the next step cannot start Redis.
        for process in self.redis:
            try:
                await asyncio.wait_for(process.wait(), 30)
            except asyncio.TimeoutError:
                process.kill()
                await process.wait()
        self.redis = []

    async def frappe(self, job, *args):
        await job.run([str(self.bench / "env" / "bin" / "python"), "-c", FRAPPE], cwd=self.bench / "sites",
                      env=self.env(BC_ARGS=json.dumps(args)))

    async def create_site(self, job):
        if self.site_dir.exists() and not self.created_site:
            raise StepError(f"The site {self.site} already exists.")
        await self.start_redis(job)
        # The "mariadb-" spellings are understood by every version.
        args = ["new-site", self.site, "--mariadb-root-username", self.c["db_user"],
                "--mariadb-root-password", self.c["db_password"], "--admin-password", self.c["admin_password"]]
        if os.environ.get("BENCHCRAFT_DB_SOCKET"):
            args += ["--db-socket", os.environ["BENCHCRAFT_DB_SOCKET"]]
        if self.created_site:
            args.append("--force")
        self.created_site = True
        await self.frappe(job, *args)
        await job.run(["bench", "use", self.site], cwd=self.bench, env=self.env())
        apps = self.ordered_apps() + [name for names in self.custom_apps.values() for name in names]
        for name in apps:
            await self.frappe(job, "--site", self.site, "install-app", name)
        self.place_folders(job)
        port = json.loads((self.bench / "sites" / "common_site_config.json").read_text())["webserver_port"]
        job.result.update(bench=str(self.bench), site=self.site, url=f"http://{self.site}:{port}")

    def place_folders(self, job):
        """Keep backups and uploaded files in the folders the user chose, linked from the site."""
        key = Path(self.c["bench_name"]) / self.site
        backups = Path(self.c["backup_path"]).expanduser() / key
        files = Path(self.c["files_path"]).expanduser() / key
        for source, target in ((self.site_dir / "private" / "backups", backups),
                               (self.site_dir / "private" / "files", files / "private"),
                               (self.site_dir / "public" / "files", files / "public")):
            if source.is_symlink():
                continue
            if target.exists() and any(target.iterdir()):
                job.log(f"{target} is not empty, so {source.name} stays inside the site.")
                continue
            target.mkdir(parents=True, exist_ok=True)
            if source.is_dir():
                for item in source.iterdir():
                    shutil.move(str(item), target / item.name)
                source.rmdir()
            source.parent.mkdir(parents=True, exist_ok=True)
            source.symlink_to(target)

    async def demo_data(self, job):
        await self.start_redis(job)
        seed = {"site": self.site, "company": self.c["company_name"].strip()}
        await job.run([str(self.bench / "env" / "bin" / "python"), str(SEED)], cwd=self.bench / "sites",
                      env=self.env(BC_SEED=json.dumps(seed)))

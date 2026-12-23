"""Find benches, measure them, and match databases to sites. Nothing here changes or deletes."""

import json
import os
import re
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import psutil

WORKERS = 6
CACHE = Path.home() / ".cache" / "benchcraft" / "scan.json"
SKIP = {"node_modules", "env", "venv", "snap", "__pycache__", "Trash"}
SYSTEM_DATABASES = {"information_schema", "mysql", "performance_schema", "sys", "test"}


def is_bench(path):
    return (path / "apps" / "frappe").is_dir() and (path / "sites").is_dir()


def find_benches(roots, depth=4):
    found = set()

    def walk(folder, level):
        try:
            if is_bench(folder):
                found.add(folder.resolve())
                return
            if level >= depth:
                return
            with os.scandir(folder) as entries:
                children = [Path(e.path) for e in entries
                            if e.is_dir(follow_symlinks=False) and not e.name.startswith(".") and e.name not in SKIP]
        except OSError:
            return
        for child in children:
            walk(child, level + 1)

    for root in roots:
        walk(Path(root).expanduser(), 0)
    return sorted(found)


def site_databases(bench):
    sites = []
    for config in sorted(bench.glob("sites/*/site_config.json")):
        try:
            # Only the database name is kept; the password in this file is ignored.
            name = json.loads(config.read_text()).get("db_name", "")
        except (OSError, ValueError, AttributeError):
            name = ""
        sites.append({"name": config.parent.name, "database": name, "path": str(config.parent)})
    return sites


def running_folders():
    folders = []
    for p in psutil.process_iter():
        try:
            folders.append(p.cwd())
        except (psutil.Error, OSError):
            pass
    return folders


def last_activity(bench):
    newest = 0
    for log in [*bench.glob("logs/*.log"), *bench.glob("sites/*/logs/*.log")]:
        try:
            newest = max(newest, log.stat().st_mtime)
        except OSError:
            pass
    return newest or None


def folder_sizes(root, wanted):
    """Read a folder once and return the size of each wanted folder inside it."""
    sizes_found = {}
    with subprocess.Popen(["du", "-k", "--", str(root)], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True) as du:
        for line in du.stdout:
            k, _, name = line.rstrip("\n").partition("\t")
            if name in wanted:
                sizes_found[name] = int(k) * 1024
    return sizes_found


def describe(bench, running):
    node = [str(p) for p in bench.glob("apps/*/node_modules") if not p.is_symlink()]
    sites = site_databases(bench)
    names = {name: str(bench / name) for name in ("apps", "env", "sites", "logs")}
    found = folder_sizes(bench, {str(bench), *node, *names.values(), *(s["path"] for s in sites)})
    parts = {name: found.get(path, 0) for name, path in names.items()}
    node_size = sum(found.get(p, 0) for p in node)
    for site in sites:
        site["size"] = found.get(site["path"], 0)
    breakdown = {"App code": max(parts["apps"] - node_size, 0), "Node packages": node_size,
                 "Python environment": parts["env"], "Sites and files": parts["sites"], "Logs": parts["logs"]}
    total = found.get(str(bench), 0)
    breakdown["Other"] = max(total - sum(breakdown.values()), 0)
    try:
        apps = (bench / "sites" / "apps.txt").read_text().split()
    except OSError:
        apps = []
    return {"path": str(bench), "name": bench.name, "size": total, "breakdown": breakdown, "apps": apps,
            "sites": sites, "last_activity": last_activity(bench), "running": is_running(bench, running)}


def is_running(bench, folders):
    return any(f == str(bench) or f.startswith(f"{bench}{os.sep}") for f in folders)


# Values that must not be shown, when a program was given them on its command line.
SECRET = re.compile(r"(?i)(--?[\w-]*(?:password|passwd|secret|token|api-?key)[\w-]*[= ]|\bMYSQL_PWD=|://[^/\s:@]*:)[^\s@]+")


def web_port(bench):
    try:
        return int(json.loads((Path(bench) / "sites" / "common_site_config.json").read_text())["webserver_port"])
    except (OSError, ValueError, KeyError, TypeError):
        return 8000


def live(benches):
    """For each bench: is its web server up, and which programs are working in its folder."""
    found = []
    for p in psutil.process_iter():
        try:
            found.append((p.cwd(), p))
        except (psutil.Error, OSError):
            pass
    result = {}
    for bench in benches:
        folder, port = str(bench), web_port(bench)
        programs, web = [], False
        for cwd, p in found:
            if not is_running(Path(folder), [cwd]):
                continue
            try:
                with p.oneshot():
                    command = SECRET.sub(r"\1••••", " ".join(p.cmdline()))
                    entry = {"pid": p.pid, "name": p.name(), "command": command[:200], "memory": p.memory_info().rss,
                             "since": p.create_time(), "folder": os.path.relpath(cwd, folder)}
                # Only a port this bench's own program listens on counts: many benches share port numbers.
                sockets = getattr(p, "net_connections", None) or p.connections  # older psutil uses the second
                entry["ports"] = sorted({c.laddr.port for c in sockets("inet") if c.status == "LISTEN"})
            except (psutil.Error, OSError):
                continue
            web = web or port in entry["ports"]
            programs.append(entry)
        result[folder] = {"web": web, "port": port, "programs": sorted(programs, key=lambda e: e["since"])}
    return result


def scan(roots):
    running = running_folders()
    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        benches = list(pool.map(lambda b: describe(b, running), find_benches(roots)))
    return {"roots": [str(Path(r).expanduser()) for r in roots], "benches": benches, "measured_at": time.time()}


def forget():
    """Drop the saved result once it no longer matches the disk."""
    CACHE.unlink(missing_ok=True)


def load_saved():
    try:
        return json.loads(CACHE.read_text())
    except (OSError, ValueError):
        return None


def save(result):
    try:
        CACHE.parent.mkdir(parents=True, exist_ok=True)
        CACHE.touch(mode=0o600)
        CACHE.write_text(json.dumps(result))
    except OSError:
        pass  # Saving only speeds up the next start.


QUERY = """SELECT VERSION(), '', '', ''
UNION ALL SELECT s.schema_name, COALESCE(SUM(t.data_length + t.index_length), 0),
  COALESCE(MAX(t.table_name = 'tabDocType'), 0), COALESCE(MAX(t.update_time), '')
FROM information_schema.schemata s LEFT JOIN information_schema.tables t ON t.table_schema = s.schema_name
GROUP BY s.schema_name"""


def query_databases(user, password):
    if not re.match(r"^[A-Za-z0-9_.-]+$", user):
        raise ValueError("Enter a valid database user")
    # The password goes through the environment so it never appears in the process list.
    env = {**os.environ, "MYSQL_PWD": password}
    socket = os.environ.get("BENCHCRAFT_DB_SOCKET")
    try:
        done = subprocess.run(
            ["mariadb", *([f"--socket={socket}"] if socket else []), "--batch", "--skip-column-names", "--connect-timeout=5", f"--user={user}", "-e", QUERY],
            capture_output=True, text=True, timeout=120, env=env)
    except FileNotFoundError:
        raise ValueError("The mariadb command is not installed")
    except subprocess.SubprocessError:
        raise ValueError("MariaDB did not answer in time")
    if done.returncode:
        if "Access denied" in done.stderr:
            raise ValueError("MariaDB refused this user or password")
        raise ValueError("Could not connect to MariaDB. Check that it is running.")
    lines = done.stdout.splitlines()
    return lines[0].split("\t")[0], [line.split("\t") for line in lines[1:]]


def classify(rows, benches):
    used = {s["database"]: f"{s['name']} in {b['name']}" for b in benches for s in b["sites"] if s["database"]}
    result = []
    for name, size, frappe, updated in rows:
        if name in SYSTEM_DATABASES:
            status, site = "system", ""
        elif name in used:
            status, site = "used", used[name]
        elif frappe == "1":
            status, site = "orphan", ""
        else:
            status, site = "other", ""
        result.append({"name": name, "size": int(float(size)), "status": status, "site": site,
                       "updated": "" if updated == "NULL" else updated})
    return sorted(result, key=lambda d: -d["size"])

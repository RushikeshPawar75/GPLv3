"""Drop unused databases and remove benches. A backup is made first unless the user turns it off for a bench;
if a wanted backup fails, nothing is removed."""

import gzip
import os
import re
import shutil
import subprocess
import tarfile
import time
from pathlib import Path

from . import inventory

BACKUPS = Path.home() / "benchcraft-backups"
NAME = r"^[A-Za-z0-9_.$-]+$"


def _mariadb(tool, user, password, *args):
    socket = os.environ.get("BENCHCRAFT_DB_SOCKET")
    command = [tool, *([f"--socket={socket}"] if socket else []), f"--user={user}", *args]
    return command, {**os.environ, "MYSQL_PWD": password}


def _sql(user, password, statement):
    command, env = _mariadb("mariadb", user, password, "--batch", "--skip-column-names", "-e", statement)
    done = subprocess.run(command, capture_output=True, text=True, env=env, timeout=600)
    if done.returncode:
        raise ValueError(done.stderr.strip() or "MariaDB refused the command")
    return done.stdout.split()


def _backup_folder():
    folder = BACKUPS / time.strftime("%Y%m%d-%H%M%S")
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    return folder


def dump(name, folder, user, password):
    target = folder / f"{name}.sql.gz"
    command, env = _mariadb("mariadb-dump", user, password, "--single-transaction", "--routines",
                            "--triggers", "--events", name)
    last = b""
    with subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=env) as process:
        with gzip.open(target, "wb", compresslevel=5) as out:
            for chunk in iter(lambda: process.stdout.read(1 << 20), b""):
                out.write(chunk)
                last = (last + chunk)[-200:]
    target.chmod(0o600)
    # The closing line shows that the dump was not cut short.
    if process.returncode or b"Dump completed" not in last:
        target.unlink(missing_ok=True)
        raise ValueError(f"Could not back up {name}, so it was not removed")
    return target


def _drop(name, user, password):
    _sql(user, password, f"DROP DATABASE `{name}`")
    # Frappe creates a database user with the same name.
    for host in _sql(user, password, f"SELECT host FROM mysql.user WHERE user = '{name}'"):
        if re.match(r"^[A-Za-z0-9_.:%-]+$", host):
            _sql(user, password, f"DROP USER '{name}'@'{host}'")


def _describe(benches):
    described = [{"name": b.name, "path": str(b), "sites": inventory.site_databases(b)} for b in benches]
    unreadable = [s["path"] for b in described for s in b["sites"] if not s["database"]]
    if unreadable:
        # Without its database name a site's data would look unused.
        raise ValueError(f"Cannot read the database name of {unreadable[0]}. Fix or remove that site first.")
    return described


def drop_databases(names, user, password, benches):
    _, rows = inventory.query_databases(user, password)
    # Checked again now, so a database that gained a site since the page loaded is kept.
    orphans = {d["name"] for d in inventory.classify(rows, _describe(benches)) if d["status"] == "orphan"}
    folder = _backup_folder()
    removed, failed = [], []
    for name in names:
        if name not in orphans or not re.match(NAME, name):
            failed.append(f"{name}: it is in use or not a Frappe database")
            continue
        try:
            dump(name, folder, user, password)
            _drop(name, user, password)
            removed.append(name)
        except (ValueError, OSError, subprocess.SubprocessError) as error:
            failed.append(f"{name}: {error}")
    return {"removed": removed, "failed": failed, "backup": str(folder)}


def unsaved_work(bench):
    """Apps whose code would be lost: changed files, unpushed commits or no Git at all."""
    found = []
    for app in sorted(bench.glob("apps/*")):
        if app.is_symlink() or not app.is_dir():
            continue
        if not (app / ".git").exists():
            found.append(f"{app.name}: not tracked by Git")
            continue

        def git(*args):
            return subprocess.run(["git", "-C", str(app), *args], capture_output=True, text=True, timeout=60).stdout

        changes = []
        if git("status", "--porcelain").strip():
            changes.append("uncommitted changes")
        if git("log", "--branches", "--not", "--remotes", "--oneline", "-1").strip():
            changes.append("commits not pushed")
        if git("stash", "list").strip():
            changes.append("stashed work")
        if changes:
            found.append(f"{app.name}: {', '.join(changes)}")
    return found


def _delete(bench, progress, start, end):
    """Delete the bench a part at a time, so the screen can show how far it is."""
    parts = []
    for entry in bench.iterdir():
        if entry.is_dir() and not entry.is_symlink():
            parts += entry.iterdir()
    for done, part in enumerate(parts):
        progress(start + (end - start) * done // len(parts), "Deleting bench files")
        if part.is_dir() and not part.is_symlink():
            shutil.rmtree(part)
        else:
            part.unlink(missing_ok=True)
    shutil.rmtree(bench)


def remove_bench(bench, confirm, user, password, benches, running, backup=True, progress=lambda percent, text: None):
    if confirm != bench.name:
        raise ValueError(f"Type {bench.name} to confirm")
    if inventory.is_running(bench, running):
        raise ValueError("Stop this bench first")
    described = _describe(benches)
    mine = inventory.site_databases(bench)
    others = {s["database"] for b in described if b["path"] != str(bench) for s in b["sites"]}
    databases = []
    if mine:
        _, rows = inventory.query_databases(user, password)
        existing = {row[0] for row in rows}
        databases = sorted({s["database"] for s in mine
                            if s["database"] in existing and s["database"] not in others
                            and re.match(NAME, s["database"])})
    folder = _backup_folder() if backup and mine else None
    progress(0, "Starting")
    if folder:
        for done, name in enumerate(databases):
            progress(40 * done // len(databases), f"Backing up database {done + 1} of {len(databases)}")
            dump(name, folder, user, password)
        progress(40, "Saving site files")
        archive = folder / f"{bench.name}-sites.tar.gz"
        with tarfile.open(archive, "w:gz") as tar:
            for site in mine:
                tar.add(site["path"], arcname=site["name"])
        archive.chmod(0o600)
    # Every wanted backup exists by this point. Links inside the bench are removed, not followed.
    _delete(bench, progress, 60 if folder else 0, 95)
    progress(95, "Removing databases")
    failed = []
    for name in databases:
        try:
            _drop(name, user, password)
        except ValueError as error:
            failed.append(f"{name}: {error}")
    return {"removed": [bench.name, *databases], "failed": failed, "backup": str(folder) if folder else ""}

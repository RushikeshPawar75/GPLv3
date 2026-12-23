"""Find unwanted files and delete the ones the user selects. The browser sends item ids, never paths."""

import hashlib
import os
import shutil
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from .inventory import WORKERS, is_running

OLD_BACKUP_DAYS = 30
CACHES = {"Trash": ".local/share/Trash", "Yarn cache": ".cache/yarn", "pip cache": ".cache/pip", "uv cache": ".cache/uv", "npm cache": ".npm/_cacache"}
# kind: (title, risk, what deleting it means)
KINDS = {
    "logs": ("Log files", "safe", "Old logs are removed and current ones emptied."),
    "pycache": ("Python cache", "safe", "Python creates these again by itself."),
    "cache": ("Download caches", "safe", "Packages are downloaded again when next needed."),
    "trash": ("Trash", "permanent", "Files you already deleted. They cannot be restored afterwards."),
    "node_modules": ("Node packages", "rebuild", "Run 'bench setup requirements' before building that bench again. Needs internet."),
    "backups": (f"Backups older than {OLD_BACKUP_DAYS} days", "permanent",
                "Cannot be recovered. The newest backup of every site is always kept."),
}


def _real_apps(bench):
    # An app that is a link points at code kept elsewhere, so it is left alone.
    return [p for p in bench.glob("apps/*") if p.is_dir() and not p.is_symlink()]


def _logs(bench):
    folders = [bench / "logs", *bench.glob("sites/*/logs")]
    return [f for folder in folders if folder.is_dir() and not folder.is_symlink()
            for f in folder.iterdir() if ".log" in f.name and f.is_file() and not f.is_symlink()]


def _pycache(bench):
    found = []
    for app in _real_apps(bench):
        for folder, names, _ in os.walk(app):
            if "__pycache__" in names:
                found.append(Path(folder) / "__pycache__")
            names[:] = [n for n in names if n not in ("__pycache__", "node_modules", ".git")]
    return [p for p in found if not p.is_symlink()]


def _node_modules(bench):
    return [p / "node_modules" for p in _real_apps(bench)
            if (p / "node_modules").is_dir() and not (p / "node_modules").is_symlink()]


def _backups(bench):
    old = []
    limit = time.time() - OLD_BACKUP_DAYS * 86400
    for folder in bench.glob("sites/*/private/backups"):
        if folder.is_symlink():
            continue
        files = [f for f in folder.iterdir() if f.is_file() and not f.is_symlink()]
        if not files:
            continue
        # Files of one backup share the timestamp before the first "-".
        newest = max(files, key=lambda f: f.stat().st_mtime).name.split("-")[0]
        old += [f for f in files if f.name.split("-")[0] != newest and f.stat().st_mtime < limit]
    return old


FINDERS = {"logs": _logs, "pycache": _pycache, "node_modules": _node_modules, "backups": _backups}


def _size(paths):
    """Total bytes on disk. du is much faster than walking the files here."""
    if not paths:
        return 0
    done = subprocess.run(["du", "-s", "-c", "-k", "--files0-from=-"], input="".join(f"{p}\0" for p in paths),
                          capture_output=True, text=True, timeout=900)
    lines = done.stdout.splitlines()
    return int(lines[-1].split("\t")[0]) * 1024 if lines else 0


def _item(kind, base, label, paths, blocked):
    title, risk, about = KINDS[kind]
    size = _size(paths)
    if not size:
        return None
    return {"id": hashlib.sha256(f"{kind}:{base}".encode()).hexdigest()[:16], "kind": kind, "title": title,
            "risk": risk, "about": about, "label": label, "path": str(base), "size": size,
            "count": len(paths), "blocked": blocked}


def _bench_items(bench, running):
    blocked = "Stop this bench first" if is_running(bench, running) else ""
    return [_item(kind, bench, bench.name, finder(bench), blocked) for kind, finder in FINDERS.items()]


def plan(benches, running, home):
    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        items = [i for group in pool.map(lambda b: _bench_items(b, running), benches) for i in group]
    for name, relative in CACHES.items():
        folder = home / relative
        if folder.is_dir() and not folder.is_symlink():
            kind = "trash" if name == "Trash" else "cache"
            items.append(_item(kind, folder, name, list(folder.iterdir()), ""))
    return sorted((i for i in items if i), key=lambda i: -i["size"])


def clean(ids, benches, running, home):
    """Delete the selected items. Everything is looked up again, so a stale page cannot widen the request."""
    wanted = set(ids)
    before = shutil.disk_usage(home).free
    removed, failed = [], []
    for item in plan(benches, running, home):
        if item["id"] not in wanted:
            continue
        name = f"{item['title']}: {item['label']}"
        if item["blocked"]:
            failed.append(f"{name} ({item['blocked']})")
            continue
        base = Path(item["path"])
        kind = item["kind"]
        paths = list(base.iterdir()) if kind in ("cache", "trash") else FINDERS[kind](base)
        errors = 0
        for path in paths:
            try:
                if path.is_dir() and not path.is_symlink():
                    shutil.rmtree(path)
                elif kind == "logs" and path.suffix == ".log":
                    os.truncate(path, 0)  # keeps the file the running tools expect
                else:
                    path.unlink(missing_ok=True)
            except OSError:
                errors += 1
        (failed if errors else removed).append(f"{name} ({errors} could not be removed)" if errors else name)
    return {"removed": removed, "failed": failed, "freed": max(shutil.disk_usage(home).free - before, 0)}

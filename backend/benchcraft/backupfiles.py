"""Frappe backup files on this computer: find them and delete the ones the user picks.

The browser sends ids, never paths. Every request searches again, so only files that are
really there and really look like backups can be read or deleted.
"""

import hashlib
import os
import re
from pathlib import Path

# "<prefix>-database.sql.gz" and so on, as Frappe and Frappe Cloud name them. A browser adds " (1)" to copies.
NAME = re.compile(r"^(?P<prefix>.+?)-(?P<kind>database|private-files|files|site_config_backup|sites|site)"
                  r"(?P<encrypted>-enc)?(?P<copy> \(\d+\))?\.(?P<extension>sql\.gz|sql|tar\.gz|tar|tgz|json)$")
EXTENSIONS = {"database": ("sql.gz", "sql"), "files": ("tar", "tgz"), "private-files": ("tar", "tgz"),
              "site_config_backup": ("json",), "site": ("tar.gz",), "sites": ("tar.gz",)}
SKIP = {"node_modules", "env", ".git", ".cache", "__pycache__", "Trash", "snap", "apps"}


def describe(path):
    """(prefix, kind, encrypted) if the file looks like a Frappe backup, else None."""
    found = NAME.match(path.name)
    if found:
        if found["extension"] not in EXTENSIONS[found["kind"]]:
            return None
        return found["prefix"] + (found["copy"] or ""), found["kind"], bool(found["encrypted"])
    # BenchCraft's own database dumps are named after the database.
    if path.name.endswith(".sql.gz") and path.parent.parent.name == "benchcraft-backups":
        return path.name[:-len(".sql.gz")], "database", False
    return None


def _walk(roots):
    seen = set()
    for root in roots:
        for folder, names, files in os.walk(Path(root).expanduser()):
            if folder in seen:
                names.clear()
                continue
            seen.add(folder)
            names[:] = [n for n in names if n not in SKIP]
            for name in files:
                yield Path(folder) / name


def _site_of(path):
    """The bench and site a file belongs to, when it lies in a site's backup folder."""
    parts = path.parts
    if len(parts) > 6 and parts[-3:-1] == ("private", "backups") and parts[-5] == "sites":
        return f"{parts[-6]} / {parts[-4]}"
    return ""


def find(roots):
    """The backups found, newest first. Files of one backup are kept together."""
    groups = {}
    for path in _walk(roots):
        described = describe(path)
        if not described or path.is_symlink():
            continue
        try:
            stat = path.stat()
        except OSError:
            continue
        prefix, kind, encrypted = described
        group = groups.setdefault((str(path.parent), prefix), {
            "name": prefix, "folder": str(path.parent), "site": _site_of(path), "files": []})
        group["files"].append({"id": hashlib.sha256(str(path).encode()).hexdigest()[:24], "name": path.name,
                               "path": str(path), "kind": kind, "encrypted": encrypted, "size": stat.st_size,
                               "modified": stat.st_mtime})
    newest = {}
    for group in groups.values():
        group["files"].sort(key=lambda f: f["kind"])
        group["modified"] = max(f["modified"] for f in group["files"])
        group["size"] = sum(f["size"] for f in group["files"])
        if group["site"]:
            best = newest.get(group["site"])
            if not best or group["modified"] > best["modified"]:
                newest[group["site"]] = group
    for group in groups.values():
        group["newest"] = newest.get(group["site"]) is group
    return sorted(groups.values(), key=lambda g: -g["modified"])


def lookup(roots, ids):
    """The files with these ids, looked for again now."""
    files = {f["id"]: f for group in find(roots) for f in group["files"]}
    if not ids or any(i not in files for i in ids):
        raise ValueError("A selected file is no longer there. Search again.")
    return [files[i] for i in ids]


def delete(files, progress=lambda percent, text: None):
    total = sum(f["size"] for f in files) or 1
    done, freed, removed, failed = 0, 0, [], []
    for number, file in enumerate(files, 1):
        progress(100 * done // total, f"Deleting file {number} of {len(files)}")
        try:
            Path(file["path"]).unlink()
            removed.append(file["name"])
            freed += file["size"]
        except OSError as error:
            failed.append(f"{file['name']}: {error.strerror}")
        done += file["size"]
    return {"removed": removed, "failed": failed, "freed": freed, "backup": ""}

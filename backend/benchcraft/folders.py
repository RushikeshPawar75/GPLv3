"""Folder suggestions and folder creation. These act on the real file system."""

from pathlib import Path

LIMIT = 50


def _resolve(text):
    path = Path(text).expanduser()
    if not path.is_absolute() or "\0" in text:
        raise ValueError("Enter a full folder path, starting with /")
    return path


def suggest(text):
    path = _resolve(text)
    # "/home/de" searches /home for "de"; "/home/" lists everything in /home.
    parent, prefix = (path, "") if text.endswith("/") else (path.parent, path.name)
    try:
        names = sorted(
            (p.name for p in parent.iterdir()
             if p.name.lower().startswith(prefix.lower())
             and (prefix.startswith(".") or not p.name.startswith("."))
             and p.is_dir()),
            key=str.lower)
    except OSError:
        names = []
    try:
        exists = path.is_dir()
    except OSError:
        exists = False
    return {"exists": exists, "folders": [str(parent / n) for n in names[:LIMIT]]}


def create(text):
    path = _resolve(text)
    try:
        path.mkdir(parents=True)
    except FileExistsError:
        raise ValueError("A file or folder with this name already exists")
    except PermissionError:
        raise ValueError("You do not have permission to create a folder there")
    except OSError as error:
        raise ValueError(f"Could not create the folder: {error.strerror}")
    return {"path": str(path)}

"""Logs of past installations. Passwords are already removed by the job that wrote them."""

import json
import re
import time
from pathlib import Path

FOLDER = Path.home() / ".local" / "share" / "benchcraft" / "history"
KEEP = 20
ID = re.compile(r"^[0-9a-f]{32}$")
# Colour and cursor codes, which only make sense in a terminal.
ANSI = re.compile(r"\x1b(\[[0-?]*[ -/]*[@-~]|\][^\x07]*\x07|.)")


def record(kind, title):
    """A callback for Job that saves it when it ends."""
    def save(job):
        try:
            FOLDER.mkdir(parents=True, exist_ok=True)
            target = FOLDER / f"{job.id}.json"
            target.touch(mode=0o600)
            target.write_text(json.dumps({
                "id": job.id, "kind": kind, "title": title, "status": job.status, "when": time.time(),
                "elapsed": int(job.finished - job.started), "logs": job.full_logs}))
            for old in _files()[KEEP:]:
                old.unlink()
        except OSError:
            pass  # A full disk must not turn a finished installation into a failed one.
    return save


def _files():
    return sorted(FOLDER.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True)


def listing():
    result = []
    for path in _files():
        try:
            entry = json.loads(path.read_text())
        except (OSError, ValueError):
            continue
        entry.pop("logs", None)
        result.append(entry)
    return result


def read(id):
    if not ID.match(id):
        raise ValueError("Unknown log")
    try:
        return json.loads((FOLDER / f"{id}.json").read_text())
    except (OSError, ValueError):
        raise ValueError("Unknown log")


def export(text, folder=None):
    """Save a log as a plain text file the user can send to someone."""
    folder = folder or Path.home() / "Downloads"
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / f"benchcraft-log-{time.strftime('%Y%m%d-%H%M%S')}.txt"
    target.write_text(ANSI.sub("", text.replace("\r\n", "\n")))
    return str(target)

"""Start and stop benches. Only benches started from here are stopped from here."""

import hashlib
import subprocess
from pathlib import Path

from .installer import bench_node, clean_env
from .jobs import stop_group

LOGS = Path.home() / ".cache" / "benchcraft"
_started = {}


def started():
    return [path for path, process in _started.items() if process.poll() is None]


def log_file(path):
    # Two benches can share a name, so the full path is part of the file name.
    return LOGS / f"{Path(path).name}-{hashlib.sha1(path.encode()).hexdigest()[:8]}.log"


def read_log(path, limit=200_000):
    """The end of the log of a bench started from here."""
    try:
        with open(log_file(path), "rb") as log:
            log.seek(max(log.seek(0, 2) - limit, 0))
            return log.read().decode(errors="replace")
    except OSError:
        return ""


def start(path):
    if path in started():
        return
    LOGS.mkdir(parents=True, exist_ok=True)
    with open(log_file(path), "w") as log:
        _started[path] = subprocess.Popen(["bench", "start"], cwd=path, env=clean_env(bench_node(path)), stdout=log,
                                          stderr=log, stdin=subprocess.DEVNULL, start_new_session=True)


def stop(path):
    process = _started.pop(path, None)
    if process and process.poll() is None:
        stop_group(process.pid)


def stop_all():
    for path in list(_started):
        stop(path)

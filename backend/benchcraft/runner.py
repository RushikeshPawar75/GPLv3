"""Start and stop benches. Only benches started from here are stopped from here."""

import subprocess
from pathlib import Path

from .installer import clean_env
from .jobs import stop_group

LOGS = Path.home() / ".cache" / "benchcraft"
_started = {}


def started():
    return [path for path, process in _started.items() if process.poll() is None]


def start(path):
    if path in started():
        return
    LOGS.mkdir(parents=True, exist_ok=True)
    with open(LOGS / f"{Path(path).name}.log", "w") as log:
        _started[path] = subprocess.Popen(["bench", "start"], cwd=path, env=clean_env(), stdout=log,
                                          stderr=log, stdin=subprocess.DEVNULL, start_new_session=True)


def stop(path):
    process = _started.pop(path, None)
    if process and process.poll() is None:
        stop_group(process.pid)


def stop_all():
    for path in list(_started):
        stop(path)

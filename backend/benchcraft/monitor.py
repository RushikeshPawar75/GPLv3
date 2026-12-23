"""Keep a short history of this computer's load, and check on each bench."""

import os
import threading
import time
import urllib.error
import urllib.request
from collections import deque
from pathlib import Path

import psutil

from . import inventory

INTERVAL = 5
SAMPLES = 360  # half an hour
_history = deque(maxlen=SAMPLES)
_lock = threading.Lock()
_thread = None


def sample():
    memory, swap, disk = psutil.virtual_memory(), psutil.swap_memory(), psutil.disk_usage(os.path.expanduser("~"))
    return {"time": time.time(), "cpu": psutil.cpu_percent(None),
            "memory": round(100 * (memory.total - memory.available) / memory.total, 1),
            "swap": swap.percent, "disk": round(100 * disk.used / (disk.used + disk.free), 1)}


def _collect():
    psutil.cpu_percent(None)  # the first reading has nothing to compare with
    while True:
        time.sleep(INTERVAL)
        value = sample()
        with _lock:
            _history.append(value)


def start():
    global _thread
    if not _thread:
        _thread = threading.Thread(target=_collect, daemon=True)
        _thread.start()


def history():
    with _lock:
        return list(_history)


def response_ms(port, site):
    """How long the site takes to answer, or None if it does not."""
    request = urllib.request.Request(f"http://127.0.0.1:{port}/api/method/ping", headers={"Host": site})
    started = time.monotonic()
    try:
        with urllib.request.urlopen(request, timeout=5) as response:
            response.read()
    except (urllib.error.URLError, OSError, ValueError):
        return None
    return round(1000 * (time.monotonic() - started))


def health(benches):
    """benches is a list of bench folders. Returns state, memory and response time for each."""
    state = inventory.live(benches)
    result = []
    for bench in benches:
        entry = state[str(bench)]
        sites = sorted(p.parent.name for p in Path(bench).glob("sites/*/site_config.json"))
        # Ask only when this bench's web server is up, or another bench on the port would answer.
        ms = response_ms(entry["port"], sites[0]) if entry["web"] and sites else None
        result.append({"path": str(bench), "name": Path(bench).name, "web": entry["web"],
                       "processes": len(entry["programs"]), "memory": sum(p["memory"] for p in entry["programs"]),
                       "site": sites[0] if sites else "", "port": entry["port"], "response_ms": ms})
    return result

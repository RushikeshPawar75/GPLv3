"""Two one-time fixes, each run only when the user asks for it."""

import json
import shutil
import subprocess
import time
from pathlib import Path

import psutil

from .elevate import as_admin

GB = 1024**3
SWAPFILE = Path("/swapfile-benchcraft")
TARGET_GB = 8
BASELINE = Path.home() / ".local" / "share" / "benchcraft" / "baseline.json"
# Fixed text: the only value put into it is a whole number of gigabytes.
SWAP_SCRIPT = """set -e
f=/swapfile-benchcraft
[ -e "$f" ] && { echo "The extra swap file already exists" >&2; exit 1; }
fallocate -l {size}G "$f"
chmod 600 "$f"
mkswap "$f" >/dev/null
swapon "$f"
grep -q "^$f " /etc/fstab || echo "$f none swap sw 0 0" >> /etc/fstab
"""


def mariadb_memory():
    total = 0
    for p in psutil.process_iter(["name", "memory_info", "username"]):
        if p.info["name"] in ("mariadbd", "mysqld") and p.info["username"] == "mysql" and p.info["memory_info"]:
            total += p.info["memory_info"].rss
    return total


def measure():
    memory, swap = psutil.virtual_memory(), psutil.swap_memory()
    return {"when": time.time(), "memory_used": memory.total - memory.available, "swap_used": swap.used,
            "swap_total": swap.total, "mariadb": mariadb_memory()}


def status():
    try:
        baseline = json.loads(BASELINE.read_text())
    except (OSError, ValueError):
        baseline = None
    now = measure()
    missing = TARGET_GB - round(now["swap_total"] / GB)
    return {"now": now, "baseline": baseline, "add_swap_gb": max(missing, 0), "target_gb": TARGET_GB,
            "disk_free": shutil.disk_usage("/").free, "has_extra": SWAPFILE.exists()}


def remember():
    """Keep today's figures to compare with later."""
    BASELINE.parent.mkdir(parents=True, exist_ok=True)
    BASELINE.write_text(json.dumps(measure()))


def add_swap():
    current = status()
    size = current["add_swap_gb"]
    if not size or current["has_extra"]:
        raise ValueError("Swap is already large enough")
    if current["disk_free"] < (size + 10) * GB:
        raise ValueError(f"Not enough free disk space for {size} GB of swap")
    as_admin(["bash", "-c", SWAP_SCRIPT.replace("{size}", str(int(size)))])


def restart_mariadb():
    before = mariadb_memory()
    as_admin(["systemctl", "restart", "mariadb"])
    time.sleep(5)
    active = subprocess.run(["systemctl", "is-active", "mariadb"], capture_output=True, text=True).stdout.strip()
    if active != "active":
        raise ValueError("MariaDB did not start again. Run: sudo systemctl status mariadb")
    return {"before": before, "after": mariadb_memory()}

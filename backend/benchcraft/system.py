"""Read-only snapshot of this computer, with plain-language reasons it may be slow."""

import os
import platform
import re
import shutil
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache

import psutil

from .installer import clean_env

GB = 1024**3


def gb(value):
    return f"{value / GB:.1f} GB"


@lru_cache(maxsize=1)
def versions():
    commands = {"MariaDB": ["mariadb", "--version"], "Redis": ["redis-server", "--version"],
                "Python": ["python3", "--version"], "Node": ["node", "--version"],
                "Yarn": ["yarn", "--version"], "Bench": ["bench", "--version"],
                "wkhtmltopdf": ["wkhtmltopdf", "--version"], "Git": ["git", "--version"]}
    def read(command):
        path = shutil.which(command[0], path=clean_env()["PATH"])
        if not path:
            return ""
        try:
            done = subprocess.run([path, *command[1:]], capture_output=True, text=True, timeout=10, env=clean_env())
            line = (done.stdout or done.stderr).strip().splitlines()[0]
            number = re.search(r"\d+\.\d+\.\d+", line)
            return number.group() if number else line
        except (OSError, subprocess.SubprocessError, IndexError):
            return "Installed, version unknown"

    with ThreadPoolExecutor() as pool:
        values = pool.map(read, commands.values())
        return [{"name": name, "version": value} for name, value in zip(commands, values)]


def _processes(seconds=0.6):
    procs = list(psutil.process_iter(["name"]))
    for p in procs:
        try:
            p.cpu_percent(None)
        except psutil.Error:
            pass
    cpu = psutil.cpu_times_percent(interval=seconds)
    groups = {}
    cores = psutil.cpu_count() or 1
    for p in procs:
        try:
            memory, used = p.memory_info().rss, p.cpu_percent(None) / cores
        except psutil.Error:
            continue
        # Only program names are reported: command lines can contain passwords.
        name = p.info["name"] or "?"
        if name.endswith("MainThread"):  # Node renames its main thread; show the program instead
            try:
                name = os.path.basename(p.exe()) or name
            except (psutil.Error, OSError):
                pass
        group = groups.setdefault(name, {"name": name, "count": 0, "memory": 0, "cpu": 0})
        group["count"] += 1
        group["memory"] += memory
        group["cpu"] += used
    return cpu, list(groups.values())


def snapshot():
    cpu, groups = _processes()
    memory, swap, disk = psutil.virtual_memory(), psutil.swap_memory(), psutil.disk_usage(os.path.expanduser("~"))
    os_name = platform.system()
    try:
        os_name = platform.freedesktop_os_release().get("PRETTY_NAME", os_name)
    except OSError:
        pass
    data = {
        "os": os_name, "kernel": platform.release(),
        "uptime_hours": round((time.time() - psutil.boot_time()) / 3600, 1),
        "cores": psutil.cpu_count(), "load": round(os.getloadavg()[0], 2),
        "cpu_percent": round(100 - cpu.idle - getattr(cpu, "iowait", 0), 1),
        "iowait": round(getattr(cpu, "iowait", 0), 1),
        "memory": {"total": memory.total, "used": memory.total - memory.available, "available": memory.available},
        "swap": {"total": swap.total, "used": swap.used},
        "disk": {"total": disk.total, "used": disk.used, "free": disk.free},
        "top_memory": sorted(groups, key=lambda g: -g["memory"])[:8],
        "top_cpu": sorted(groups, key=lambda g: -g["cpu"])[:8],
        "versions": versions(),
    }
    data["findings"] = diagnose(data)
    return data


def diagnose(data):
    """Return findings, most serious first. Each has a level, a title and what to do."""
    found = []

    def add(level, title, advice):
        found.append({"level": level, "title": title, "advice": advice})

    memory, swap, disk = data["memory"], data["swap"], data["disk"]
    hungry = ", ".join(f"{g['name']} ({gb(g['memory'])})" for g in data["top_memory"][:3])
    available = memory["available"] / memory["total"]
    if available < 0.10:
        add("critical", f"Memory is almost full: {gb(memory['available'])} free", f"Close what you do not need. Largest: {hungry}.")
    elif available < 0.20:
        add("warning", f"Memory is getting low: {gb(memory['available'])} free", f"Largest: {hungry}.")
    if swap["total"] and swap["used"] / swap["total"] > 0.25 and swap["used"] > GB / 2:
        add("warning" if available >= 0.20 else "critical", f"Using swap: {gb(swap['used'])}",
            "Some memory has been moved to disk, which is much slower. Closing large programs or adding RAM helps.")
    if data["cpu_percent"] > 80 or data["load"] > data["cores"]:
        busy = ", ".join(f"{g['name']} ({g['cpu']:.0f}%)" for g in data["top_cpu"][:3])
        add("warning", f"Processor is busy: {data['cpu_percent']:.0f}% used, load {data['load']} on {data['cores']} cores",
            f"Busiest right now: {busy}.")
    if data["iowait"] > 10:
        add("warning", f"Waiting on the disk {data['iowait']:.0f}% of the time", "A copy, backup, build or heavy query may be running.")
    used = disk["used"] / (disk["used"] + disk["free"])
    if used > 0.95:
        add("critical", f"Disk is almost full: {gb(disk['free'])} free", "Open Storage to see what is using space.")
    elif used > 0.85:
        add("warning", f"Disk is {used:.0%} full: {gb(disk['free'])} free", "Open Storage to see what is using space.")
    return sorted(found, key=lambda f: f["level"] != "critical")

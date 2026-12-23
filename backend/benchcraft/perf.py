"""What is using this computer, grouped into things a person can decide to close or stop.

Nothing here acts on its own. Every action takes ids chosen by the user, and the list is
read again before acting, so only things that are really there and not locked are touched.
"""

import os
import re
import subprocess
from pathlib import Path

import psutil

from . import inventory, runner
from .elevate import as_admin

# Services a user may reasonably stop, with what happens when they do.
SERVICES = {
    "mariadb": ("MariaDB database", "Every Frappe site stops working until it is started again."),
    "redis-server": ("Redis (system)", "Benches that use the system Redis stop working."),
    "docker": ("Docker", "All running containers stop."),
    "containerd": ("Container runtime", "Containers cannot run without it."),
    "anydesk": ("AnyDesk", "Nobody can connect to this computer with AnyDesk."),
    "tailscaled": ("Tailscale VPN", "The VPN disconnects, including remote access over it."),
    "cups": ("Printing", "You cannot print."),
    "cups-browsed": ("Printer discovery", "Network printers are not found."),
    "bluetooth": ("Bluetooth", "Bluetooth mice, keyboards and headsets disconnect."),
    "ModemManager": ("Mobile broadband", "SIM and USB modems stop working."),
    "avahi-daemon": ("Network discovery", "Other devices are harder to find on the network."),
}
# Parts of the desktop. Closing them would log the user out or freeze the screen.
SYSTEM = re.compile(r"^(systemd|\(sd-pam\)|gnome-shell|gnome-session.*|gdm.*|Xorg|Xwayland|mutter.*|dbus.*|pipewire.*|"
                    r"wireplumber|pulseaudio|gsd-.*|gvfs.*|xdg-.*|at-spi.*|ibus.*|evolution-.*|goa-.*|gnome-keyring.*|"
                    r"tracker-.*|dconf-service|gjs.*|update-notifier|snapd-desktop.*|ssh-agent|gpg-agent)$")
# A program started by one of these is an app of its own.
LAUNCHERS = re.compile(r"^(systemd|gnome-shell|gnome-session.*|bash|zsh|sh|dash|fish|tmux.*|screen|sshd.*|gnome-terminal.*|"
                       r"konsole|sudo|su|login|init)$")
NAMES = {"chrome": "Google Chrome", "firefox": "Firefox", "firefox-bin": "Firefox", "code": "VS Code",
         "msedge": "Microsoft Edge", "brave": "Brave", "slack": "Slack", "teams": "Teams", "nautilus": "Files",
         "soffice.bin": "LibreOffice", "thunderbird": "Thunderbird", "postman": "Postman", "node": "Node program"}


def _read():
    """One look at every process: pid -> facts. Command lines are not kept."""
    found = {}
    for p in psutil.process_iter():
        try:
            with p.oneshot():
                info = {"proc": p, "name": p.name(), "ppid": p.ppid(), "uid": p.uids().real,
                        "rss": p.memory_info().rss}
        except psutil.Error:
            continue
        if info["name"].endswith("MainThread"):
            try:
                info["name"] = os.path.basename(p.exe()) or info["name"]
            except (psutil.Error, OSError):
                pass
        try:
            info["cwd"] = p.cwd()
        except (psutil.Error, OSError):
            info["cwd"] = ""
        found[p.pid] = info
    return found


def _own_family(processes):
    """BenchCraft, what started it and what it started: closing these would close this window."""
    family = set()
    pid = os.getpid()
    while pid > 1 and pid in processes:
        family.add(pid)
        pid = processes[pid]["ppid"]
    for pid, info in processes.items():
        parent = info["ppid"]
        while parent > 1 and parent in processes:
            if parent == os.getpid():
                family.add(pid)
                break
            parent = processes[parent]["ppid"]
    return family


def _app_root(pid, processes, uid):
    while True:
        parent = processes.get(processes[pid]["ppid"])
        if not parent or parent["uid"] != uid or LAUNCHERS.match(parent["name"]) or SYSTEM.match(parent["name"]):
            return pid
        pid = processes[pid]["ppid"]


def _memory(members):
    """Memory that closing these would free. Shared memory is counted once, so it is not overstated."""
    total = 0
    for info in members:
        try:
            total += info["proc"].memory_full_info().pss
        except (psutil.Error, AttributeError):
            total += info["rss"]
    return total


def _cpu(groups, seconds=0.5):
    members = [m for g in groups for m in g]
    for m in members:
        try:
            m["proc"].cpu_percent(None)
        except psutil.Error:
            pass
    psutil.cpu_times_percent(interval=seconds)
    cores = psutil.cpu_count() or 1
    for m in members:
        try:
            m["cpu"] = m["proc"].cpu_percent(None) / cores
        except psutil.Error:
            m["cpu"] = 0


def service_state():
    """Which of the known services exist and run, and how much memory each uses."""
    names = [f"{n}.service" for n in SERVICES]
    done = subprocess.run(["systemctl", "show", "--property=Id,LoadState,ActiveState,MemoryCurrent", *names],
                          capture_output=True, text=True)
    result = {}
    for block in done.stdout.split("\n\n"):
        values = dict(line.split("=", 1) for line in block.splitlines() if "=" in line)
        name = values.get("Id", "").removesuffix(".service")
        if name in SERVICES and values.get("LoadState") == "loaded":
            memory = values.get("MemoryCurrent", "")
            result[name] = {"active": values.get("ActiveState") == "active",
                            "memory": int(memory) if memory.isdigit() and int(memory) < 1 << 60 else 0}
    return result


def collect(bench_paths):
    """Return (items, members) where members maps an item id to its processes."""
    processes = _read()
    uid = os.getuid()
    family = _own_family(processes)
    benches = [str(b) for b in bench_paths]
    started = runner.started()
    groups, meta, taken = {}, {}, set()

    def put(id, pid, **details):
        meta.setdefault(id, details)
        groups.setdefault(id, []).append(processes[pid])
        taken.add(pid)

    for pid, info in processes.items():
        if info["uid"] != uid or pid in family or LAUNCHERS.match(info["name"]):
            continue
        for path in benches:
            if info["cwd"] == path or info["cwd"].startswith(path + os.sep):
                if info["name"] in ("mariadb-dump", "mysqldump"):
                    put(f"backup:{path}", pid, kind="backup", name=Path(path).name,
                        about="Stops this backup. The file it was writing is unusable.", locked=False)
                else:
                    put(f"bench:{path}", pid, kind="bench", name=Path(path).name,
                        about="Stops the web server and workers of this bench.", locked=False)
                break
    for pid, info in processes.items():
        if info["uid"] != uid or pid in family or pid in taken or LAUNCHERS.match(info["name"]):
            continue
        if SYSTEM.match(info["name"]):
            put("system:desktop", pid, kind="system", name="Desktop and session",
                about="Needed for your screen, sound and sign-in.", locked=True)
            continue
        root = processes[_app_root(pid, processes, uid)]["name"]
        name = NAMES.get(root, root)
        put(f"app:{name}", pid, kind="app", name=name, about="Asks the app to quit. Save your work first.", locked=False)
    for pid in family:
        if pid in processes and processes[pid]["uid"] == uid and not LAUNCHERS.match(processes[pid]["name"]):
            put("system:benchcraft", pid, kind="system", name="BenchCraft and what started it",
                about="Closing this would close BenchCraft.", locked=True)

    _cpu(list(groups.values()))
    items = [{"id": id, **meta[id], "count": len(members), "memory": _memory(members),
              "cpu": round(sum(m.get("cpu", 0) for m in members), 1),
              "started_here": id.startswith("bench:") and id[6:] in started, "running": True}
             for id, members in groups.items()]
    for name, state in service_state().items():
        title, about = SERVICES[name]
        items.append({"id": f"service:{name}", "kind": "service", "name": title, "about": about, "locked": False,
                      "running": state["active"], "memory": state["memory"], "cpu": None, "count": None,
                      "started_here": False})
    items = [i for i in items if i["locked"] or i["kind"] == "service" or i["memory"] > 20 * 1024**2
             or i["kind"] in ("bench", "backup")]
    return sorted(items, key=lambda i: -i["memory"]), groups


def listing(bench_paths):
    items, _ = collect(bench_paths)
    memory, swap = psutil.virtual_memory(), psutil.swap_memory()
    return {"items": items, "memory": {"total": memory.total, "available": memory.available},
            "swap": {"total": swap.total, "used": swap.used}}


def stop(ids, bench_paths, force=False, wait=8):
    """Close or stop what the user chose. Returns the names that stopped and those still running."""
    items, groups = collect(bench_paths)
    chosen = [i for i in items if i["id"] in set(ids) and not i["locked"] and i["running"]]
    stopped, remaining, services, waiting = [], [], [], {}
    for item in chosen:
        if item["kind"] == "service":
            services.append(item)
            continue
        members = groups[item["id"]]
        pids = {m["proc"].pid for m in members}
        # A normal quit goes to the first process of each app, which closes its own helpers.
        targets = members if force or item["kind"] != "app" else [m for m in members if m["ppid"] not in pids]
        if item["started_here"]:
            runner.stop(item["id"][6:])
        for member in targets:
            try:
                member["proc"].kill() if force else member["proc"].terminate()
            except psutil.Error:
                pass
        waiting[item["id"]] = (item["name"], [m["proc"] for m in members])
    _, alive = psutil.wait_procs([p for _, procs in waiting.values() for p in procs], timeout=wait)
    for name, procs in waiting.values():
        still = [p for p in procs if p in alive and p.is_running() and p.status() != psutil.STATUS_ZOMBIE]
        (remaining if still else stopped).append(name)
    if services:
        # One command, so Ubuntu asks for the password only once.
        units = [i["id"].split(":", 1)[1] for i in services]
        as_admin(["systemctl", "stop", *units, *(["docker.socket"] if "docker" in units else [])])
        stopped += [i["name"] for i in services]
    return {"stopped": stopped, "remaining": remaining}


def start_service(name):
    if name not in SERVICES:
        raise ValueError("Unknown service")
    as_admin(["systemctl", "start", name])

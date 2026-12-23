"""Set up a fresh Ubuntu computer with everything Frappe needs."""

import asyncio
import os
import platform
import shutil
import subprocess
from pathlib import Path

from .downloads import HOME_BIN, link, node_folder, unpack
from .installer import clean_env, node_major
from .jobs import StepError

SUPPORTED_UBUNTU = ("22.04", "24.04")
NODE_MAJOR = 24
PACKAGES = ["git", "curl", "xz-utils", "build-essential", "pkg-config", "python3-dev", "python3-venv",
            "libffi-dev", "libssl-dev", "libmariadb-dev", "mariadb-server", "mariadb-client",
            "redis-server", "cron", "xvfb", "libfontconfig1", "wkhtmltopdf"]

# Runs as administrator. It is fixed text: package names arrive as arguments and the
# database password on standard input, so neither can change what it does.
ROOT_SCRIPT = r"""
set -e
export DEBIAN_FRONTEND=noninteractive
IFS= read -r DB_PASSWORD || true
if [ "$#" -gt 0 ]; then
  apt-get update
  apt-get install -y "$@"
fi
service_up() { systemctl enable --now "$1" 2>/dev/null || service "$1" start; }
if [ -n "$DB_PASSWORD" ]; then
  printf '%s\n' '[mysqld]' 'character-set-client-handshake = FALSE' 'character-set-server = utf8mb4' \
    'collation-server = utf8mb4_unicode_ci' '[mysql]' 'default-character-set = utf8mb4' \
    > /etc/mysql/mariadb.conf.d/99-frappe.cnf
  systemctl restart mariadb 2>/dev/null || service mariadb restart
  # "unix_socket OR password" keeps sudo access to the database working.
  printf "ALTER USER 'root'@'localhost' IDENTIFIED VIA unix_socket OR mysql_native_password USING PASSWORD('%s');\n" \
    "$DB_PASSWORD" | mariadb
  echo "Database is ready."
fi
service_up mariadb
service_up redis-server
"""


def which(name):
    return shutil.which(name, path=clean_env()["PATH"])


def missing_packages():
    missing = []
    for name in PACKAGES:
        done = subprocess.run(["dpkg-query", "-W", "-f=${Status}", name], capture_output=True, text=True)
        if "install ok installed" not in done.stdout:
            missing.append(name)
    return missing


def status():
    try:
        release = platform.freedesktop_os_release()
    except OSError:
        release = {}
    missing = missing_packages()
    items = [{"name": "Ubuntu packages", "ok": not missing, "detail": ", ".join(missing) or "All installed",
              "fix": f"sudo apt update && sudo apt install -y {' '.join(missing)}" if missing else ""}]
    major = node_major()
    items.append({"name": "Node.js", "ok": major >= NODE_MAJOR, "detail": f"v{major}" if major else "Not installed", "fix": ""})
    for name, label, fix in (("yarn", "Yarn", "npm install -g --prefix ~/.local yarn"),
                             ("uv", "uv (Python manager)", ""), ("bench", "Frappe Bench", "uv tool install frappe-bench")):
        items.append({"name": label, "ok": bool(which(name)), "detail": which(name) or "Not installed",
                      "fix": "" if which(name) else fix})
    version = release.get("VERSION_ID", "")
    return {"os": release.get("PRETTY_NAME", "Unknown system"),
            "supported": release.get("ID") == "ubuntu" and version in SUPPORTED_UBUNTU,
            "ready": all(i["ok"] for i in items), "needs_database": "mariadb-server" in missing, "items": items}


def elevation():
    """How to run one command as administrator."""
    if os.geteuid() == 0:
        return []
    if os.environ.get("BENCHCRAFT_ELEVATE"):
        return os.environ["BENCHCRAFT_ELEVATE"].split()
    if shutil.which("pkexec"):
        return ["pkexec"]  # shows Ubuntu's own password window
    raise StepError("pkexec is missing, so administrator rights cannot be requested.")


class Preparer:
    def __init__(self, db_password=""):
        self.db_password = db_password

    def steps(self):
        return [("packages", "Ubuntu packages and database (asks for your password)", self.packages),
                ("node", "Node.js and Yarn", self.node), ("bench", "uv and Frappe Bench", self.bench),
                ("verify", "Final check", self.verify)]

    async def packages(self, job):
        missing = missing_packages()
        if not missing and not self.db_password:
            job.log("Nothing to install.")
            return
        job.locked = True  # an administrator task cannot be stopped from here
        try:
            await job.run([*elevation(), "/bin/bash", "-c", ROOT_SCRIPT, "benchcraft-setup", *missing],
                          env=clean_env(), stdin=f"{self.db_password}\n")
        finally:
            job.locked = False

    async def node(self, job):
        if node_major() < NODE_MAJOR:
            folder = await asyncio.to_thread(node_folder, job, NODE_MAJOR)
            for tool in ("node", "npm", "npx"):
                link(folder / "bin" / tool, tool)
        if not which("yarn"):
            await job.run([which("npm"), "install", "-g", "--prefix", str(Path.home() / ".local"), "yarn"],
                          env=clean_env())

    async def bench(self, job):
        if not which("uv"):
            name = f"uv-{platform.machine()}-unknown-linux-gnu.tar.gz"
            url = f"https://github.com/astral-sh/uv/releases/latest/download/{name}"
            folder = await asyncio.to_thread(unpack, job, url, f"{url}.sha256", name)
            for tool in ("uv", "uvx"):
                link(folder / tool, tool)
        if not which("bench"):
            await job.run([which("uv"), "tool", "install", "frappe-bench"], env=clean_env())

    async def verify(self, job):
        result = await asyncio.to_thread(status)
        bad = [i["name"] for i in result["items"] if not i["ok"]]
        if bad:
            raise StepError(f"Still missing: {', '.join(bad)}")
        job.log("This computer is ready for Frappe.")

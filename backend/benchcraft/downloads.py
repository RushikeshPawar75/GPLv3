"""Download tools from their publishers, check them, and keep them in the user's own folder."""

import hashlib
import platform
import shutil
import subprocess
import urllib.request
from pathlib import Path

from .jobs import StepError

HOME_BIN = Path.home() / ".local" / "bin"
TOOLS = Path.home() / ".local" / "share" / "benchcraft"


def download(url, target):
    with urllib.request.urlopen(url, timeout=120) as response, open(target, "wb") as out:
        shutil.copyfileobj(response, out)


def fetch_verified(job, url, sums_url, name, target):
    """Download a file and check it against the publisher's SHA-256 list."""
    with urllib.request.urlopen(sums_url, timeout=60) as response:
        sums = dict(reversed(line.split()) for line in response.read().decode().splitlines() if line.strip())
    expected = sums.get(name) or sums.get(f"*{name}")
    job.log(f"Downloading {name}")
    download(url, target)
    digest = hashlib.sha256(Path(target).read_bytes()).hexdigest()
    if digest != expected:
        Path(target).unlink()
        raise StepError(f"The download of {name} is damaged. Please retry.")


def link(source, name):
    HOME_BIN.mkdir(parents=True, exist_ok=True)
    target = HOME_BIN / name
    if target.is_symlink():
        target.unlink()
    if not target.exists():
        target.symlink_to(source)


def unpack(job, url, sums_url, name):
    TOOLS.mkdir(parents=True, exist_ok=True)
    archive = TOOLS / name
    fetch_verified(job, url, sums_url, name, archive)
    # The system's tar is used because tarfile on Ubuntu 22.04 rejects valid links in the Node archive.
    listing = subprocess.run(["tar", "-tf", str(archive)], capture_output=True, text=True, check=True).stdout
    top = listing.split("/", 1)[0]
    subprocess.run(["tar", "-xf", str(archive), "-C", str(TOOLS)], check=True)
    archive.unlink()
    return TOOLS / top


def node_folder(job, major):
    """The folder of a Node.js release line, downloading it the first time."""
    arch = {"x86_64": "x64", "aarch64": "arm64"}.get(platform.machine())
    if not arch:
        raise StepError(f"Unsupported processor: {platform.machine()}")
    present = sorted(TOOLS.glob(f"node-v{major}.*-linux-{arch}/bin/node"))
    if present:
        return present[-1].parent.parent
    base = f"https://nodejs.org/dist/latest-v{major}.x"
    with urllib.request.urlopen(f"{base}/SHASUMS256.txt", timeout=60) as response:
        listing = response.read().decode()
    name = next(line.split()[1] for line in listing.splitlines() if line.endswith(f"-linux-{arch}.tar.xz"))
    return unpack(job, f"{base}/{name}", f"{base}/SHASUMS256.txt", name)

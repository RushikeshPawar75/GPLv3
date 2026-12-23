"""Read branch and release names from a Git repository without cloning it."""

import os
import re
import subprocess

URL = r"^(https://|git@)[^\s]+$"
REF = r"^[A-Za-z0-9._/][A-Za-z0-9._/+-]*$"

_cache = {}


def _natural(name):
    return [(1, int(p)) if p.isdigit() else (0, p) for p in re.split(r"(\d+)", name)]


def parse(output):
    default, branches, tags = "", [], []
    for line in output.splitlines():
        value, _, name = line.partition("\t")
        if value.startswith("ref: refs/heads/") and name == "HEAD":
            default = value.removeprefix("ref: refs/heads/")
        elif name.startswith("refs/heads/"):
            branches.append(name.removeprefix("refs/heads/"))
        elif name.startswith("refs/tags/") and not name.endswith("^{}"):
            tags.append(name.removeprefix("refs/tags/"))
    return {"default": default, "branches": sorted(branches, key=_natural, reverse=True),
            "tags": sorted(tags, key=_natural, reverse=True)}


def read_refs(url):
    if not re.match(URL, url):
        raise ValueError("Start with https:// or git@")
    if url not in _cache:
        env = {**os.environ, "GIT_TERMINAL_PROMPT": "0", "GIT_SSH_COMMAND": "ssh -oBatchMode=yes"}
        try:
            done = subprocess.run(
                ["git", "ls-remote", "--symref", "--", url, "HEAD", "refs/heads/*", "refs/tags/*"],
                capture_output=True, text=True, timeout=30, env=env, check=True)
        except (subprocess.SubprocessError, OSError):
            raise ValueError("Could not read this repository. Check the address and your connection.")
        _cache[url] = parse(done.stdout)
    return _cache[url]

"""Run one fixed command as administrator. Ubuntu shows its own password window."""

import os
import shlex
import subprocess


def as_admin(argv, stdin=None, timeout=600):
    prefix = shlex.split(os.environ.get("BENCHCRAFT_ELEVATE", "pkexec"))
    try:
        done = subprocess.run([*prefix, *argv], input=stdin, capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.SubprocessError) as error:
        raise ValueError(f"Could not ask for permission: {error}")
    if done.returncode in (126, 127):
        raise ValueError("Permission was not given, so nothing was changed")
    if done.returncode:
        raise ValueError((done.stderr or done.stdout).strip().splitlines()[-1:][0] if (done.stderr or done.stdout).strip()
                         else "The command failed")
    return done.stdout

"""Scheduled backups: one bench at a time, at low priority, with a clear record of each run.

A single hourly cron entry runs "python -m benchcraft.backups". A bench is due when its last
good backup is older than the latest scheduled time, so a backup missed while the computer
was off runs within the hour after it is switched on again.
"""

import fcntl
import gzip
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import time
import uuid
from datetime import datetime, timedelta
from pathlib import Path

from .installer import bench_node, clean_env

CONFIG = Path.home() / ".config" / "benchcraft" / "backups.json"
STATE = Path.home() / ".local" / "share" / "benchcraft" / "backup-state.json"
MARK = "# benchcraft-backups"
EVERY = ("6h", "daily", "weekly", "off")
DEFAULTS = {"time": "13:00", "keep_daily": 7, "keep_weekly": 4, "copy_to": "", "benches": {}}
# Files written by "bench backup": date, time, then the site and kind.
BACKUP_FILE = re.compile(r"^(\d{8}_\d{6})-.+?(\.sql\.gz|\.sql|\.tar|\.tgz|\.json)$")
# A crontab line that runs a bench backup by itself.
OLD_JOB = re.compile(r"\bbench\b.*\bbackup\b")


def _load(path, default):
    try:
        return {**default, **json.loads(path.read_text())}
    except (OSError, ValueError):
        return dict(default)


def _save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_suffix(".partial")
    partial.write_text(json.dumps(value, indent=1))
    partial.replace(path)


def config():
    return _load(CONFIG, DEFAULTS)


def state():
    return _load(STATE, {"benches": {}, "removed_jobs": []})


def slot(every, at, now):
    """The latest scheduled moment at or before now."""
    hour, minute = map(int, at.split(":"))
    today = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if every == "6h":
        step = timedelta(hours=6)
        start = today - timedelta(days=1)
        while start + step <= now:
            start += step
        return start
    if every == "daily":
        return today if today <= now else today - timedelta(days=1)
    monday = today - timedelta(days=today.weekday())
    return monday if monday <= now else monday - timedelta(days=7)


def next_run(every, at, last, now):
    if every == "off":
        return None
    if not last or datetime.fromtimestamp(last) < slot(every, at, now):
        return now.timestamp()
    step = {"6h": timedelta(hours=6), "daily": timedelta(days=1), "weekly": timedelta(days=7)}[every]
    return (slot(every, at, now) + step).timestamp()


def outdated(folder, keep_daily, keep_weekly):
    """Backup files that the keep rule no longer needs. The newest backup is always kept."""
    sets = {}
    try:
        for path in Path(folder).iterdir():
            match = BACKUP_FILE.match(path.name)
            if match and path.is_file():
                sets.setdefault(match.group(1), []).append(path)
    except OSError:
        return []
    keep, days, weeks = set(), {}, {}
    # Only backups that hold a database count, so a lone settings file never displaces a real one.
    full = sorted((s for s, files in sets.items() if any(".sql" in f.name for f in files)), reverse=True)
    for stamp in full:
        when = datetime.strptime(stamp, "%Y%m%d_%H%M%S")
        for bucket, key, limit in ((days, when.date(), keep_daily), (weeks, when.isocalendar()[:2], keep_weekly)):
            if key not in bucket and len(bucket) < limit:
                bucket[key] = stamp
                keep.add(stamp)
    keep.update(full[:1])
    return [f for stamp, files in sets.items() if stamp not in keep for f in files]


def newest_backup(bench):
    stamps = [m.group(1) for folder in backup_folders(bench) for f in folder.iterdir()
              if ".sql" in f.name and (m := BACKUP_FILE.match(f.name))]
    return datetime.strptime(max(stamps), "%Y%m%d_%H%M%S").timestamp() if stamps else None


def backup_folders(bench):
    return sorted(p for p in Path(bench).glob("sites/*/private/backups") if p.is_dir())


def crontab_read():
    done = subprocess.run(["crontab", "-l"], capture_output=True, text=True)
    if done.returncode and "no crontab" not in done.stderr:
        raise ValueError("Could not read your crontab")
    return done.stdout.splitlines() if not done.returncode else []


def crontab_write(lines):
    done = subprocess.run(["crontab", "-"], input="".join(f"{l}\n" for l in lines), capture_output=True, text=True)
    if done.returncode:
        raise ValueError(f"Could not save your crontab: {done.stderr.strip()}")


def is_old_job(line):
    return not line.lstrip().startswith("#") and MARK not in line and bool(OLD_JOB.search(line))


def job_lines():
    root = Path(__file__).resolve().parents[1]
    command = f"PYTHONPATH={shlex.quote(str(root))} {shlex.quote(sys.executable)} -m benchcraft.backups >/dev/null 2>&1"
    return [f"0 * * * * {command} {MARK}", f"@reboot sleep 300 && {command} {MARK}"]


def job_folder(line):
    match = re.search(r"\bcd\s+(\S+)", line)
    return match.group(1).rstrip("/") if match else None


def taken_over(lines, benches):
    """Old jobs the queue replaces: those of listed benches, and those whose folder is gone.

    A job for a bench that is not in the list, or one we cannot read, is left exactly as it is.
    """
    known = {str(b) for b in benches}
    replaced, missing = [], []
    for line in filter(is_old_job, lines):
        folder = job_folder(line)
        if folder and not (Path(folder) / "sites").is_dir():
            missing.append(folder)
            replaced.append(line)
        elif folder and str(Path(folder).resolve()) in known:
            replaced.append(line)
    return replaced, missing


def suggested(lines, bench):
    """The schedule closest to what the bench already has, so saving does not silently reduce it."""
    for line in filter(is_old_job, lines):
        folder = job_folder(line)
        if folder and str(Path(folder).resolve()) == str(bench):
            hours = line.split()[1] if len(line.split()) > 1 else ""
            return "6h" if "/" in hours or "," in hours else "weekly" if line.split()[4] != "*" else "daily"
    return "off"


def preview(values, benches):
    """What saving these settings would change, without changing anything."""
    lines = crontab_read()
    replaced, missing = taken_over(lines, benches)
    files = [f for path, entry in values["benches"].items() if entry != "off"
             for folder in backup_folders(path)
             for f in outdated(folder, values["keep_daily"], values["keep_weekly"])]
    return {"old_jobs": len(replaced), "missing": missing, "kept": sum(map(is_old_job, lines)) - len(replaced),
            "delete_files": len(files), "delete_bytes": sum(f.stat().st_size for f in files if f.exists())}


def validate(values, benches):
    if not re.match(r"^([01]\d|2[0-3]):[0-5]\d$", values["time"]):
        raise ValueError("Enter the time as hours and minutes, like 13:00")
    if not 1 <= values["keep_daily"] <= 90 or not 0 <= values["keep_weekly"] <= 52:
        raise ValueError("Keep 1 to 90 daily and 0 to 52 weekly copies")
    known = {str(b) for b in benches}
    if any(path not in known or every not in EVERY for path, every in values["benches"].items()):
        raise ValueError("Unknown bench or schedule")
    if values["copy_to"]:
        target = Path(values["copy_to"]).expanduser()
        if not target.is_dir() or not os.access(target, os.W_OK):
            raise ValueError("The copy folder does not exist or cannot be written to. Connect the drive first.")


def apply(values, benches):
    """Save the schedule and replace the separate cron backups with the single queue."""
    validate(values, benches)
    lines = crontab_read()
    current = state()
    CONFIG.parent.mkdir(parents=True, exist_ok=True)
    saved = CONFIG.parent / f"crontab-before-{time.strftime('%Y%m%d-%H%M%S')}.txt"
    saved.touch(mode=0o600)
    saved.write_text("".join(f"{l}\n" for l in lines))
    old, _ = taken_over(lines, benches)
    # A bench whose old job also saved uploaded files keeps doing so.
    with_files = {str(Path(job_folder(l)).resolve()) for l in old if "--with-files" in l and job_folder(l)}
    _save(CONFIG, {**values, "with_files": sorted(with_files | set(config().get("with_files", [])))})
    current["removed_jobs"] = list(dict.fromkeys(current["removed_jobs"] + old))
    _save(STATE, current)
    crontab_write([l for l in lines if l not in old and MARK not in l] + job_lines())
    return {"saved_crontab": str(saved), "removed": len(old)}


def restore():
    """Take out the queue and put the earlier backup jobs back."""
    current = state()
    lines = [l for l in crontab_read() if MARK not in l]
    back = [l for l in current["removed_jobs"] if l not in lines]
    crontab_write(lines + back)
    current["removed_jobs"] = []
    _save(STATE, current)
    return {"restored": len(back)}


def backup_bench(bench, settings):
    """Back up every site of one bench. Returns the record of the run."""
    started = time.time()
    result = {"when": started, "ok": False, "error": ""}
    env = clean_env(bench_node(bench))
    # cron starts with a very short PATH, and bench is often installed in /usr/local/bin.
    env["PATH"] += os.pathsep + "/usr/local/bin"
    # Lowest processor and disk priority, so the computer stays usable meanwhile.
    low = ["nice", "-n", "19", *(["ionice", "-c", "3"] if shutil.which("ionice") else [])]
    try:
        files = ["--with-files"] if str(bench) in settings.get("with_files", []) else []
        done = subprocess.run([*low, "bench", "--site", "all", "backup", *files], cwd=bench, env=env, capture_output=True,
                              text=True, timeout=3600)
        if done.returncode:
            lines = (done.stderr or done.stdout).strip().splitlines()
            raise ValueError(lines[-1][:300] if lines else "bench backup failed")
        result["ok"] = True
        result["copied"] = copy_out(bench, settings["copy_to"])
        for folder in backup_folders(bench):
            for path in outdated(folder, settings["keep_daily"], settings["keep_weekly"]):
                path.unlink(missing_ok=True)
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        result["error"] = str(error) or type(error).__name__
    result["seconds"] = round(time.time() - started)
    return result


def copy_out(bench, target):
    """Copy backups that are not yet in the second location. Returns how many were copied."""
    if not target:
        return 0
    target = Path(target).expanduser()
    # A drive that is not connected must be reported, not silently replaced by a local folder.
    if not target.is_dir():
        raise ValueError(f"Backup made, but the copy folder {target} is not there")
    copied = 0
    for folder in backup_folders(bench):
        into = target / Path(bench).name / folder.parents[1].name
        into.mkdir(parents=True, exist_ok=True, mode=0o700)
        for source in folder.iterdir():
            if BACKUP_FILE.match(source.name) and not (into / source.name).exists():
                partial = into / f"{source.name}.partial"
                shutil.copy2(source, partial)
                partial.replace(into / source.name)
                copied += 1
    return copied


def run(only=None, now=None):
    """Back up what is due, or the one bench asked for. Only one run happens at a time."""
    STATE.parent.mkdir(parents=True, exist_ok=True)
    with open(STATE.parent / "backup.lock", "w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            return False
        settings = config()
        paths = [only] if only else list(settings["benches"])
        for path in paths:
            every = settings["benches"].get(path, "off")
            last = state()["benches"].get(path, {})
            moment = now or datetime.now()
            good = last.get("good") or newest_backup(path)
            if not only and (every == "off" or next_run(every, settings["time"], good, moment) > moment.timestamp()):
                continue
            if not (Path(path) / "sites").is_dir():
                record = {"when": time.time(), "ok": False, "error": "The bench folder is not there", "seconds": 0}
            else:
                record = backup_bench(path, settings)
            current = state()
            record["good"] = record["when"] if record["ok"] else last.get("good")
            record["tested"] = last.get("tested")
            current["benches"][path] = record
            _save(STATE, current)
        return True


def overview(benches):
    settings, current, now = config(), state(), datetime.now()
    lines = crontab_read()
    rows = []
    for bench in benches:
        path = str(bench)
        every = settings["benches"].get(path, "off")
        record = current["benches"].get(path, {})
        record = {**record, "good": record.get("good") or newest_backup(path)}
        files = [f for folder in backup_folders(path) for f in folder.iterdir() if BACKUP_FILE.match(f.name)]
        rows.append({"path": path, "name": Path(path).name, "every": every, "suggested": suggested(lines, bench), "last": record,
                     "next": next_run(every, settings["time"], record["good"], now),
                     "files": len(files), "bytes": sum(f.stat().st_size for f in files if f.exists())})
    return {"settings": settings, "benches": rows, "scheduled": any(MARK in l for l in lines),
            "old_jobs": sum(map(is_old_job, lines)), "removed_jobs": len(current["removed_jobs"])}


def test_restore(bench, user, password):
    """Load the newest database backup into a throwaway database, count its tables, then drop it."""
    if not re.match(r"^[A-Za-z0-9_.-]+$", user):
        raise ValueError("Enter a valid database user")
    dumps = sorted((f for folder in backup_folders(bench) for f in folder.glob("*.sql.gz")
                    if BACKUP_FILE.match(f.name) and "-enc" not in f.name), key=lambda f: f.name)
    if not dumps:
        raise ValueError("There is no database backup to test yet")
    newest = dumps[-1]
    try:
        with gzip.open(newest, "rb") as dump:
            # A dump that names its own database could write over a real one.
            if any(re.match(rb"\s*(USE\s|CREATE\s+DATABASE|DROP\s+DATABASE)", line, re.I) for line in dump):
                raise ValueError("This backup names a database, so it is not safe to test here")
    except (OSError, EOFError):
        raise ValueError(f"{newest.name} is damaged")
    socket = os.environ.get("BENCHCRAFT_DB_SOCKET")
    client = ["mariadb", *([f"--socket={socket}"] if socket else []), f"--user={user}"]
    env = {**os.environ, "MYSQL_PWD": password}
    name = f"benchcraft_test_{uuid.uuid4().hex[:10]}"

    def sql(*args, **kwargs):
        done = subprocess.run([*client, *args], capture_output=True, env=env, timeout=1800, **kwargs)
        if done.returncode:
            text = done.stderr.decode(errors="replace").strip()
            raise ValueError("MariaDB refused this user or password" if "Access denied" in text else text[-300:])
        return done.stdout.decode()

    sql("-e", f"CREATE DATABASE `{name}`")
    try:
        with gzip.open(newest, "rb") as dump:
            sql("--one-database", name, input=dump.read())
        tables = int(sql("-N", "-e", f"SELECT COUNT(*) FROM information_schema.tables WHERE table_schema='{name}'"))
    finally:
        sql("-e", f"DROP DATABASE `{name}`")
    if not tables:
        raise ValueError("The backup loaded but holds no tables")
    current = state()
    current["benches"].setdefault(str(bench), {})["tested"] = time.time()
    _save(STATE, current)
    return {"file": newest.name, "tables": tables}


if __name__ == "__main__":
    run(sys.argv[1] if len(sys.argv) > 1 else None)

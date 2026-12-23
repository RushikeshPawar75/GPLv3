import os
import time

from benchcraft import cleanup


def make(path, text="x" * 5000, age_days=0):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    if age_days:
        then = time.time() - age_days * 86400
        os.utime(path, (then, then))
    return path


def test_removes_only_selected_unwanted_files(tmp_path):
    bench, home = tmp_path / "b1", tmp_path / "home"
    home.mkdir()
    code = make(bench / "apps" / "frappe" / "hooks.py")
    cached = make(bench / "apps" / "frappe" / "__pycache__" / "a.pyc")
    package = make(bench / "apps" / "frappe" / "node_modules" / "p" / "i.js")
    current = make(bench / "logs" / "web.log")
    rotated = make(bench / "logs" / "web.log.1")
    backups = bench / "sites" / "a" / "private" / "backups"
    old = make(backups / "20260101_000000-a-database.sql.gz", age_days=90)
    newest = make(backups / "20260201_000000-a-database.sql.gz", age_days=60)
    outside = make(tmp_path / "shared" / "node_modules" / "keep.js")
    (bench / "apps" / "linked").symlink_to(tmp_path / "shared")
    pip = make(home / ".cache" / "pip" / "wheel")

    items = {i["kind"]: i for i in cleanup.plan([bench], [], home)}
    assert set(items) == {"logs", "pycache", "node_modules", "backups", "cache"}

    busy = cleanup.clean([items["logs"]["id"]], [bench], [str(bench / "sites")], home)
    assert busy["failed"] and rotated.exists()

    cleanup.clean([items[k]["id"] for k in ("logs", "pycache", "backups")], [bench], [], home)
    assert not rotated.exists() and current.stat().st_size == 0
    assert not cached.exists() and not old.exists()
    assert code.exists() and newest.exists() and outside.exists()
    assert package.exists() and pip.exists()  # not selected

    cleanup.clean([items[k]["id"] for k in ("node_modules", "cache")], [bench], [], home)
    assert not package.exists() and not pip.exists() and outside.exists() and code.exists()

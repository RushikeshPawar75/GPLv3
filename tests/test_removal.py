"""Uses a private, temporary MariaDB server; skipped where MariaDB is not installed."""

import gzip
import json
import os
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

import pytest

from benchcraft import backups, removal

SERVER = shutil.which("mariadbd") or ("/usr/sbin/mariadbd" if Path("/usr/sbin/mariadbd").exists() else None)


@pytest.fixture
def database(monkeypatch):
    if not SERVER or not shutil.which("mariadb-install-db"):
        pytest.skip("MariaDB server is not installed")
    root = Path(tempfile.mkdtemp(prefix="bc"))
    socket = root / "s"
    subprocess.run(["mariadb-install-db", "--no-defaults", f"--datadir={root / 'data'}",
                    "--auth-root-authentication-method=normal"], check=True, capture_output=True)
    server = subprocess.Popen([SERVER, "--no-defaults", f"--datadir={root / 'data'}", f"--socket={socket}",
                               "--skip-networking"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(300):
        if socket.exists():
            break
        time.sleep(0.1)

    def sql(statement):
        return subprocess.run(["mariadb", "--no-defaults", f"--socket={socket}", "-uroot", "-N", "-e", statement],
                              check=True, capture_output=True, text=True).stdout.split()

    sql("create user 't'@'localhost' identified by 'pw'; grant all on *.* to 't'@'localhost' with grant option")
    monkeypatch.setenv("BENCHCRAFT_DB_SOCKET", str(socket))
    monkeypatch.setattr(removal, "BACKUPS", root / "backups")
    yield sql
    server.terminate()
    server.wait()
    shutil.rmtree(root)


def make_bench(root, name, database):
    bench = root / name
    (bench / "apps" / "frappe").mkdir(parents=True)
    (bench / "sites" / "a.localhost").mkdir(parents=True)
    (bench / "sites" / "a.localhost" / "site_config.json").write_text(json.dumps({"db_name": database}))
    return bench


def frappe_database(sql, name):
    sql(f"create database {name}; create table {name}.tabDocType(n int); insert into {name}.tabDocType values (7);"
        f"create user '{name}'@'localhost' identified by 'x'")


def test_drops_only_unused_databases_after_backup(database, tmp_path):
    for name in ("_used", "_old"):
        frappe_database(database, name)
    database("create database shop")
    bench = make_bench(tmp_path, "b1", "_used")
    result = removal.drop_databases(["_used", "_old", "shop", "mysql"], "t", "pw", [bench])
    assert result["removed"] == ["_old"] and len(result["failed"]) == 3
    left = database("show databases")
    assert "_old" not in left and {"_used", "shop", "mysql"} <= set(left)
    assert database("select count(*) from mysql.user where user='_old'") == ["0"]
    with gzip.open(Path(result["backup"]) / "_old.sql.gz", "rt") as dump:
        assert "(7)" in dump.read()


def test_removes_bench_only_when_confirmed_and_stopped(database, tmp_path):
    frappe_database(database, "_one")
    bench = make_bench(tmp_path, "b1", "_one")
    outside = tmp_path / "shared"
    outside.mkdir()
    (bench / "apps" / "linked").symlink_to(outside)
    (outside / "keep.py").write_text("x")
    for confirm, running in (("wrong", []), ("b1", [str(bench / "sites")])):
        with pytest.raises(ValueError):
            removal.remove_bench(bench, confirm, "t", "pw", [bench], running)
    with pytest.raises(ValueError):  # no backup possible, so nothing is removed
        removal.remove_bench(bench, "b1", "t", "wrong", [bench], [])
    assert bench.exists()
    result = removal.remove_bench(bench, "b1", "t", "pw", [bench], [])
    assert not bench.exists() and (outside / "keep.py").exists()
    assert "_one" not in database("show databases")
    assert (Path(result["backup"]) / "_one.sql.gz").exists() and (Path(result["backup"]) / "b1-sites.tar.gz").exists()


def test_restore_test_uses_a_throwaway_database(database, tmp_path, monkeypatch):
    sql = database
    monkeypatch.setattr(backups, "STATE", tmp_path / "state.json")
    folder = tmp_path / "b1" / "sites" / "a.localhost" / "private" / "backups"
    folder.mkdir(parents=True)
    good = folder / "20261223_060000-a_localhost-database.sql.gz"
    good.write_bytes(gzip.compress(b"CREATE TABLE t (i int); INSERT INTO t VALUES (1);"))
    assert backups.test_restore(tmp_path / "b1", "t", "pw")["tables"] == 1
    assert "benchcraft_test_" not in sql("SHOW DATABASES")
    good.write_bytes(gzip.compress(b"USE mysql;\nDROP TABLE user;"))
    with pytest.raises(ValueError, match="names a database"):
        backups.test_restore(tmp_path / "b1", "t", "pw")


def test_removes_bench_without_backup_only_when_asked(database, tmp_path):
    frappe_database(database, "_two")
    bench = make_bench(tmp_path, "b2", "_two")
    result = removal.remove_bench(bench, "b2", "t", "pw", [bench], [], backup=False)
    assert not bench.exists() and "_two" not in database("show databases")
    assert result["backup"] == "" and not removal.BACKUPS.exists()


def test_reports_progress_up_to_the_end(database, tmp_path):
    frappe_database(database, "_three")
    bench = make_bench(tmp_path, "b3", "_three")
    seen = []
    removal.remove_bench(bench, "b3", "t", "pw", [bench], [], progress=lambda percent, text: seen.append(percent))
    assert seen == sorted(seen) and seen[0] == 0 and seen[-1] == 95 and not bench.exists()


def test_drops_one_site_and_keeps_the_rest(database, tmp_path):
    frappe_database(database, "_gone")
    frappe_database(database, "_stays")
    bench = make_bench(tmp_path, "b4", "_gone")
    other = bench / "sites" / "other"
    other.mkdir()
    (other / "site_config.json").write_text('{"db_name": "_stays"}')
    gone = next(s for s in removal.inventory.site_databases(bench) if s["database"] == "_gone")["name"]
    (bench / "sites" / "currentsite.txt").write_text(gone)
    with pytest.raises(ValueError):
        removal.drop_site(bench, gone, "wrong", "t", "pw", [bench], [])
    with pytest.raises(ValueError):  # no backup possible, so nothing is dropped
        removal.drop_site(bench, gone, gone, "t", "wrong", [bench], [])
    assert (bench / "sites" / gone).exists()
    result = removal.drop_site(bench, gone, gone, "t", "pw", [bench], [])
    assert not (bench / "sites" / gone).exists() and other.exists() and not (bench / "sites" / "currentsite.txt").exists()
    left = database("show databases")
    assert "_gone" not in left and "_stays" in left
    assert (Path(result["backup"]) / "_gone.sql.gz").exists() and (Path(result["backup"]) / f"{gone}-site.tar.gz").exists()

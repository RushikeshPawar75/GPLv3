import gzip
import shlex
import subprocess
import sys
import time
from datetime import datetime

from benchcraft import backups, perf


def dump(folder, stamp):
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{stamp}-a_localhost-database.sql.gz").write_bytes(gzip.compress(b"CREATE TABLE t (i int);"))
    (folder / f"{stamp}-a_localhost-site_config_backup.json").write_text("{}")


def test_schedule_runs_missed_backups_once():
    now = datetime(2026, 12, 23, 9, 0)
    assert backups.slot("daily", "13:00", now) == datetime(2026, 12, 22, 13, 0)
    assert backups.slot("6h", "13:00", now) == datetime(2026, 12, 23, 7, 0)
    assert backups.slot("weekly", "13:00", now) == datetime(2026, 12, 21, 13, 0)
    old, fresh = datetime(2026, 12, 20).timestamp(), datetime(2026, 12, 22, 14).timestamp()
    assert backups.next_run("daily", "13:00", old, now) == now.timestamp()
    assert backups.next_run("daily", "13:00", fresh, now) == datetime(2026, 12, 23, 13).timestamp()
    assert backups.next_run("off", "13:00", None, now) is None


def test_keep_rule_only_touches_backup_files(tmp_path):
    for stamp in ("20261201_060000", "20261222_060000", "20261222_180000", "20261223_060000"):
        dump(tmp_path, stamp)
    (tmp_path / "notes.txt").write_text("mine")
    gone = {f.name[:15] for f in backups.outdated(tmp_path, 2, 0)}
    assert gone == {"20261201_060000", "20261222_060000"}
    assert all(f.name != "notes.txt" for f in backups.outdated(tmp_path, 1, 0))
    assert "20261223_060000" not in {f.name[:15] for f in backups.outdated(tmp_path, 1, 0)}


def test_replace_and_restore_crontab(tmp_path, monkeypatch):
    table = ["0 */6 * * * cd /gone && /usr/local/bin/bench --site all backup >> x.log # auto",
             "5 1 * * * /usr/bin/something-else", "# cd /x && bench backup"]
    original = list(table)
    monkeypatch.setattr(backups, "CONFIG", tmp_path / "c" / "backups.json")
    monkeypatch.setattr(backups, "STATE", tmp_path / "s" / "state.json")
    monkeypatch.setattr(backups, "crontab_read", lambda: list(table))
    monkeypatch.setattr(backups, "crontab_write", lambda lines: table.__setitem__(slice(None), lines))
    values = {**backups.DEFAULTS, "benches": {}}
    assert backups.preview(values, [])["missing"] == ["/gone"]
    result = backups.apply(values, [])
    assert result["removed"] == 1 and open(result["saved_crontab"]).read().splitlines() == original
    assert table[:2] == original[1:] and sum(backups.MARK in l for l in table) == 2
    backups.apply(values, [])  # saving again must not add the queue twice
    assert sum(backups.MARK in l for l in table) == 2
    assert backups.restore() == {"restored": 1}
    assert sorted(table) == sorted(original)


def test_run_records_failure_and_copy(tmp_path, monkeypatch):
    bench = tmp_path / "b1"
    dump(bench / "sites" / "a.localhost" / "private" / "backups", "20261223_060000")
    out = tmp_path / "drive"
    out.mkdir()
    monkeypatch.setattr(backups, "CONFIG", tmp_path / "backups.json")
    monkeypatch.setattr(backups, "STATE", tmp_path / "state.json")
    backups._save(backups.CONFIG, {**backups.DEFAULTS, "copy_to": str(out), "benches": {str(bench): "daily"}})
    real = subprocess.run
    monkeypatch.setattr(backups.subprocess, "run", lambda argv, **kw: real(["true"], **kw))
    assert backups.run()
    record = backups.state()["benches"][str(bench)]
    assert record["ok"] and record["copied"] == 2 and len(list((out / "b1" / "a.localhost").iterdir())) == 2
    monkeypatch.setattr(backups.subprocess, "run", lambda argv, **kw: real(["sh", "-c", "echo broke >&2; exit 1"], **kw))
    backups.run(str(bench))
    failed = backups.state()["benches"][str(bench)]
    assert failed["error"] == "broke" and failed["good"] == record["good"]


def test_stops_only_what_was_chosen_and_never_itself(tmp_path, monkeypatch):
    bench = tmp_path / "b1"
    bench.mkdir()
    monkeypatch.setattr(perf, "service_state", lambda: {})
    # Started through a shell that exits, so it is not a child of the test (and so not "BenchCraft").
    pid = int(subprocess.run(f"cd {shlex.quote(str(bench))}; nohup {shlex.quote(sys.executable)} -c 'import time; time.sleep(60)' >/dev/null 2>&1 & echo $!",
                             shell=True, capture_output=True, text=True).stdout)
    time.sleep(0.5)  # let the program take the place of the shell that starts it
    items = {i["id"]: i for i in perf.listing([bench])["items"]}
    assert f"bench:{bench}" in items and items["system:benchcraft"]["locked"]
    assert perf.stop(["system:benchcraft", "app:nothing"], [bench]) == {"stopped": [], "remaining": []}
    assert perf.stop([f"bench:{bench}"], [bench]) == {"stopped": ["b1"], "remaining": []}
    assert not perf.psutil.pid_exists(pid) or perf.psutil.Process(pid).status() == perf.psutil.STATUS_ZOMBIE


def test_keeps_jobs_of_unlisted_benches_and_suggests_the_current_schedule(tmp_path):
    for name in ("listed", "other"):
        (tmp_path / name / "sites").mkdir(parents=True)
    lines = [f"0 */6 * * * cd {tmp_path}/listed && bench --site all backup --with-files",
             f"0 1 * * * cd {tmp_path}/other && bench --site all backup", "0 2 * * * /opt/scripts/bench backup"]
    replaced, missing = backups.taken_over(lines, [tmp_path / "listed"])
    assert replaced == lines[:1] and not missing
    assert backups.suggested(lines, tmp_path / "listed") == "6h"
    assert backups.suggested(lines, tmp_path / "other") == "daily"
    assert backups.suggested(lines, tmp_path / "none") == "off"


def test_existing_backups_count_as_done(tmp_path):
    dump(tmp_path / "sites" / "a.localhost" / "private" / "backups", "20261223_060000")
    assert backups.newest_backup(tmp_path) == datetime(2026, 12, 23, 6).timestamp()

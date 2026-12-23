import asyncio

from benchcraft import history, monitor
from benchcraft.jobs import Job


def test_progress_lines_passwords_and_history(tmp_path, monkeypatch):
    monkeypatch.setattr(history, "FOLDER", tmp_path / "history")

    async def step(job):
        await job.run(["sh", "-c", r"printf 'a 10%%\ra 90%%\ra 100%%\nwin\r\npw s3cret\n\033[31mred\033[0m\n'"])
        job.log("note")

    async def run():
        job = Job([("x", "Step", step)], ["s3cret"], history.record("install", "t"))
        job.start()
        await job.task
        return job

    job = asyncio.run(run())
    assert job.logs == ["== Step", "a 100%", "win", "pw ••••", "\x1b[31mred\x1b[0m", "note", "Finished."]
    assert job.total == len(job.logs) and job.snapshot()["steps"][0]["seconds"] is not None
    assert [e["status"] for e in history.listing()] == ["done"]
    saved = history.read(job.id)
    assert "s3cret" not in str(saved)
    text = open(history.export("\n".join(saved["logs"]), tmp_path)).read()
    assert "red" in text and "\x1b" not in text


def test_history_rejects_other_paths():
    for bad in ("../x", "a" * 31, ""):
        try:
            history.read(bad)
        except ValueError:
            continue
        raise AssertionError(bad)


def test_health_of_a_stopped_bench(tmp_path):
    (tmp_path / "sites" / "a.localhost").mkdir(parents=True)
    (tmp_path / "sites" / "a.localhost" / "site_config.json").write_text("{}")
    got = monitor.health([tmp_path])[0]
    assert got["site"] == "a.localhost" and got["processes"] == 0 and got["response_ms"] is None
    assert set(monitor.sample()) == {"time", "cpu", "memory", "swap", "disk"}


def test_live_tells_web_server_from_other_programs(tmp_path):
    import socket
    import subprocess
    import sys
    import time

    from benchcraft import inventory

    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    (tmp_path / "sites").mkdir()
    (tmp_path / "sites" / "common_site_config.json").write_text('{"webserver_port": %d}' % port)
    other = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)", "--admin-password", "s3cret"], cwd=tmp_path)
    try:
        time.sleep(0.5)
        got = inventory.live([tmp_path])[str(tmp_path)]
        assert not got["web"] and len(got["programs"]) == 1 and "s3cret" not in got["programs"][0]["command"]
        server = subprocess.Popen([sys.executable, "-m", "http.server", str(port), "-b", "127.0.0.1"], cwd=tmp_path,
                                  stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            time.sleep(1.5)
            assert inventory.live([tmp_path])[str(tmp_path)]["web"]
        finally:
            server.kill()
            server.wait()
    finally:
        other.kill()
        other.wait()

import asyncio
import time

from fastapi.testclient import TestClient

from benchcraft import gitrefs
from benchcraft.api import create_app

CONFIG = {
    "version": "version-15", "bench_name": "b1", "bench_path": "/tmp/b", "backup_path": "/tmp/k",
    "files_path": "/tmp/f", "apps": ["erpnext"], "refs": {"frappe": "version-15", "erpnext": "v15.0.0"}, "custom_apps": [], "site_name": "a.localhost",
    "data_mode": "auto", "company_name": "Acme",
    "admin_password": "adm-secret", "db_user": "root", "db_password": "db-secret",
}
AUTH = {"X-Token": "t"}


class FakeInstaller:
    """Stands in for the real installer: the second step fails once."""

    fail = True
    delay = 0.001

    def __init__(self, config):
        self.config = config

    def steps(self):
        async def ok(job):
            job.log(f"using {self.config['db_password']}")
            await asyncio.sleep(self.delay)

        async def flaky(job):
            if self.fail:
                self.fail = False
                await job.run(["sh", "-c", "echo boom; exit 3"])

        return [("a", "First", ok), ("b", "Second", flaky)]


def client(**attributes):
    installer = type("Installer", (FakeInstaller,), attributes)
    return TestClient(create_app("t", installer), base_url="http://127.0.0.1")


def wait(c, status):
    for _ in range(300):
        job = c.get("/api/job", headers=AUTH).json()
        if job["status"] == status:
            return job
        time.sleep(0.01)
    raise AssertionError(f"never reached {status}")


def test_token_and_host_required():
    with client() as c:
        assert c.get("/api/catalog").status_code == 401
        assert c.get("/api/catalog", headers={**AUTH, "Host": "evil.example"}).status_code == 400


def test_bad_input_rejected():
    with client() as c:
        for change in ({"bench_name": "a; rm"}, {"version": "v1"}, {"apps": ["hrms"]}, {"refs": {"frappe": "version-15"}}, {"refs": {"frappe": "-x", "erpnext": "y"}},
                       {"apps": []}, {"custom_apps": [{"url": "https://x/y", "branch": "-x"}]}):
            assert c.post("/api/job", headers=AUTH, json={**CONFIG, **change}).status_code == 422, change


def test_fail_retry_finish_without_logging_passwords():
    with client() as c:
        c.post("/api/job", headers=AUTH, json=CONFIG)
        failed = wait(c, "failed")
        assert failed["steps"][1]["state"] == "failed" and "boom" in failed["logs"]
        c.post("/api/job/retry", headers=AUTH)
        done = wait(c, "done")
        assert done["progress"] == 100 and "db-secret" not in str(done)


def test_cancel_and_stream():
    with client(delay=5) as c:
        c.post("/api/job", headers=AUTH, json=CONFIG)
        assert c.post("/api/job", headers=AUTH, json=CONFIG).status_code == 409
        with c.websocket_connect("ws://127.0.0.1/api/job/stream") as ws:
            ws.send_text("t")
            assert ws.receive_json()["status"] == "running"
        assert c.post("/api/job/cancel", headers=AUTH).json()["status"] == "cancelled"


def test_folders(tmp_path):
    with client() as c:
        (tmp_path / "alpha").mkdir()
        (tmp_path / ".hidden").mkdir()
        (tmp_path / "file").write_text("x")
        got = c.get("/api/folders", headers=AUTH, params={"path": f"{tmp_path}/"}).json()
        assert got == {"exists": True, "folders": [str(tmp_path / "alpha")]}
        new = str(tmp_path / "alpha" / "new")
        assert c.post("/api/folders", headers=AUTH, json={"path": new}).status_code == 200
        assert (tmp_path / "alpha" / "new").is_dir()
        assert c.post("/api/folders", headers=AUTH, json={"path": new}).status_code == 400
        assert c.post("/api/folders", headers=AUTH, json={"path": "relative"}).status_code == 400
        assert c.post("/api/folders", json={"path": new}).status_code == 401


def test_parse_refs():
    out = ("ref: refs/heads/develop\tHEAD\nabc\tHEAD\na\trefs/heads/version-9\nb\trefs/heads/version-15\n"
           "c\trefs/tags/v15.9.0\nd\trefs/tags/v15.10.0\ne\trefs/tags/v15.10.0^{}\n")
    assert gitrefs.parse(out) == {"default": "develop", "branches": ["version-15", "version-9"],
                                  "tags": ["v15.10.0", "v15.9.0"]}
    with client() as c:
        assert c.post("/api/refs", headers=AUTH, json={"url": "ext::sh -c id"}).status_code == 400

import json

from benchcraft import inventory, system

GB = 1024**3


def test_finds_and_measures_bench(tmp_path):
    bench = tmp_path / "work" / "b1"
    (bench / "apps" / "frappe" / "node_modules").mkdir(parents=True)
    (bench / "sites" / "a.localhost").mkdir(parents=True)
    (bench / "sites" / "apps.txt").write_text("frappe\nerpnext\n")
    (bench / "sites" / "a.localhost" / "site_config.json").write_text(json.dumps({"db_name": "_abc", "db_password": "s3cret"}))
    result = inventory.scan([str(tmp_path)])
    [found] = result["benches"]
    assert found["apps"] == ["frappe", "erpnext"] and found["size"] > 0 and not found["running"]
    assert found["sites"][0]["database"] == "_abc"
    assert "s3cret" not in json.dumps(result)


def test_classify_databases():
    benches = [{"name": "b1", "sites": [{"name": "a", "database": "_used"}]}]
    rows = [["_used", "10", "1", "NULL"], ["_old", "30", "1", ""], ["shop", "20", "0", ""], ["mysql", "5", "0", ""]]
    got = {d["name"]: d["status"] for d in inventory.classify(rows, benches)}
    assert got == {"_used": "used", "_old": "orphan", "shop": "other", "mysql": "system"}


def snapshot(**change):
    base = {"memory": {"total": 16 * GB, "available": 8 * GB}, "swap": {"total": 4 * GB, "used": 0},
            "disk": {"used": 50 * GB, "free": 50 * GB}, "cpu_percent": 10, "iowait": 0, "load": 1, "cores": 8,
            "top_memory": [{"name": "chrome", "memory": 3 * GB}], "top_cpu": [{"name": "chrome", "cpu": 5}]}
    return {**base, **change}


def test_diagnose():
    assert system.diagnose(snapshot()) == []
    bad = system.diagnose(snapshot(memory={"total": 16 * GB, "available": GB}, disk={"used": 90, "free": 10}))
    assert [f["level"] for f in bad] == ["critical", "warning"] and "chrome" in bad[0]["advice"]

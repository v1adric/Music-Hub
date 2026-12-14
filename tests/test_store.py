import time

from app.jobs import JobManager
from app.store import JobStore


def make_row(job_id, status, created_at):
    return {
        "id": job_id,
        "url": "https://youtu.be/abc",
        "status": status,
        "created_at": created_at,
        "returncode": None,
        "log": [],
    }


def wait_for(condition, timeout=5.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if condition():
            return True
        time.sleep(0.05)
    return False


def test_save_and_load_roundtrip(tmp_path):
    store = JobStore(tmp_path / "jobs.db")
    row = make_row("a1", "done", "2026-01-01T00:00:00+00:00")
    row["log"] = ["строка 1", "line 2"]
    store.save(row)

    loaded = JobStore(tmp_path / "jobs.db").load_all()
    assert loaded == [{**row, "returncode": None}]


def test_save_updates_existing_row(tmp_path):
    store = JobStore(tmp_path / "jobs.db")
    store.save(make_row("a1", "queued", "2026-01-01T00:00:00+00:00"))
    store.save({**make_row("a1", "done", "2026-01-01T00:00:00+00:00"), "returncode": 0})

    rows = store.load_all()
    assert len(rows) == 1
    assert rows[0]["status"] == "done"
    assert rows[0]["returncode"] == 0


def test_prune_keeps_latest_finished_and_active(tmp_path):
    store = JobStore(tmp_path / "jobs.db")
    for i in range(5):
        store.save(make_row(f"d{i}", "done", f"2026-01-0{i + 1}T00:00:00+00:00"))
    store.save(make_row("q", "queued", "2026-01-01T00:00:00+00:00"))

    store.prune(keep=2)

    ids = {row["id"] for row in store.load_all()}
    assert ids == {"d3", "d4", "q"}


def test_restart_recovers_jobs(tmp_path, monkeypatch):
    db = tmp_path / "jobs.db"
    store = JobStore(db)
    store.save(make_row("run1", "running", "2026-01-01T00:00:00+00:00"))
    store.save(make_row("wait1", "queued", "2026-01-01T00:00:01+00:00"))

    monkeypatch.setattr("app.jobs.download", lambda url, on_line=None, **kw: 0)
    manager = JobManager(store)

    # Прерванная задача помечена как failed, ожидавшая отработала после перезапуска
    assert manager.get("run1").status == "failed"
    assert wait_for(lambda: manager.get("wait1").status == "done")

    # И всё это сохранено в базе
    def persisted():
        statuses = {r["id"]: r["status"] for r in JobStore(db).load_all()}
        return statuses == {"run1": "failed", "wait1": "done"}

    assert wait_for(persisted)
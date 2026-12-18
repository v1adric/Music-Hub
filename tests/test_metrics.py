import time

from fastapi.testclient import TestClient
from prometheus_client import REGISTRY

from app.main import app

client = TestClient(app)


def sample(name, labels=None):
    return REGISTRY.get_sample_value(name, labels or {}) or 0.0


def test_metrics_endpoint_exposes_our_metrics():
    response = client.get("/metrics")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/plain")
    assert "musichub_jobs_active" in response.text


def test_rejected_url_is_counted():
    before = sample("musichub_urls_rejected_total")
    client.post("/download", json={"url": "https://evil.example/x"})
    assert sample("musichub_urls_rejected_total") == before + 1


def test_http_metrics_use_route_template():
    client.get("/jobs/abc123")
    labels = {"method": "GET", "path": "/jobs/{job_id}", "status": "404"}
    assert sample("musichub_http_requests_total", labels) >= 1
    # Реальный id в метках не должен появляться: иначе число рядов растёт бесконечно
    assert "abc123" not in client.get("/metrics").text


def test_finished_job_is_counted(monkeypatch):
    def fake_download(url, on_line=None, **kwargs):
        return 0

    monkeypatch.setattr("app.jobs.download", fake_download)
    before = sample("musichub_jobs_finished_total", {"status": "done"})

    job_id = client.post("/download", json={"url": "https://youtu.be/abc"}).json()["id"]
    for _ in range(50):
        if client.get(f"/jobs/{job_id}").json()["status"] == "done":
            break
        time.sleep(0.1)

    assert sample("musichub_jobs_finished_total", {"status": "done"}) == before + 1
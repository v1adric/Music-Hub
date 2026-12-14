import time
from pathlib import Path

from fastapi.testclient import TestClient

from app.downloader import build_command
from app.main import app

client = TestClient(app)


def test_health():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_rejects_non_youtube_url():
    response = client.post("/download", json={"url": "https://evil.example/video"})
    assert response.status_code == 422


def test_rejects_non_http_scheme():
    response = client.post("/download", json={"url": "file:///etc/passwd"})
    assert response.status_code == 422


def test_unknown_job_returns_404():
    assert client.get("/jobs/does-not-exist").status_code == 404


def test_build_command_puts_url_after_double_dash():
    url = "https://youtu.be/abc"
    cmd = build_command(url, Path("c.conf"), Path("music"), Path("archive.txt"))
    assert cmd[-2:] == ["--", url]
    assert "--config-locations" in cmd


def test_download_flow_with_fake_yt_dlp(monkeypatch):
    """Полный путь POST -> очередь -> воркер -> статус, но без настоящего yt-dlp."""

    def fake_download(url, on_line=None, **kwargs):
        on_line("fake line")
        return 0

    monkeypatch.setattr("app.jobs.download", fake_download)

    response = client.post("/download", json={"url": "https://youtu.be/abc"})
    assert response.status_code == 202
    job_id = response.json()["id"]

    data = {}
    for _ in range(50):
        data = client.get(f"/jobs/{job_id}").json()
        if data["status"] in ("done", "failed"):
            break
        time.sleep(0.1)

    assert data["status"] == "done"
    assert "fake line" in data["log"]
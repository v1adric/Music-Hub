"""Этап 2: HTTP API над очередью загрузок.

Запуск из корня репозитория:
    uvicorn app.main:app --reload
Документация и «песочница» для запросов: http://127.0.0.1:8000/docs
"""
from pathlib import Path
from urllib.parse import urlparse

from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from app.jobs import JobManager
from app.store import JobStore, default_db_path

# Принимаем только ссылки на YouTube: ссылку присылает пользователь, ей нельзя верить.
ALLOWED_HOSTS = {"youtube.com", "www.youtube.com", "music.youtube.com", "m.youtube.com", "youtu.be"}

app = FastAPI(title="Music Hub")
jobs = JobManager(JobStore(default_db_path()))


class DownloadRequest(BaseModel):
    url: str


def validate_url(url: str) -> None:
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or parsed.hostname not in ALLOWED_HOSTS:
        raise HTTPException(
            status_code=422,
            detail="Разрешены только ссылки на YouTube / YouTube Music",
        )


@app.post("/download", status_code=202)  # 202 Accepted: принято, но ещё не выполнено
def create_download(req: DownloadRequest) -> dict:
    validate_url(req.url)
    return jobs.submit(req.url).to_dict()


@app.get("/jobs")
def list_jobs() -> list[dict]:
    return [job.to_dict(tail=3) for job in jobs.list()]


@app.get("/jobs/{job_id}")
def get_job(job_id: str) -> dict:
    job = jobs.get(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Задача не найдена")
    return job.to_dict()


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


# Монтируем в самом конце: маршруты выше (/download, /jobs, /docs) проверяются раньше,
# а всё остальное (включая "/") отдаётся из app/static.
app.mount("/", StaticFiles(directory=Path(__file__).parent / "static", html=True), name="static")
"""Этап 2: HTTP API над очередью загрузок.

Запуск из корня репозитория:
    uvicorn app.main:app --reload
Документация и «песочница» для запросов: http://127.0.0.1:8000/docs
"""
import time
from pathlib import Path
from urllib.parse import urlparse

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.staticfiles import StaticFiles
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from pydantic import BaseModel

from app import metrics
from app.jobs import JobManager
from app.store import JobStore, default_db_path

# Принимаем только ссылки на YouTube: ссылку присылает пользователь, ей нельзя верить.
ALLOWED_HOSTS = {"youtube.com", "www.youtube.com", "music.youtube.com", "m.youtube.com", "youtu.be"}

app = FastAPI(title="Music Hub")
jobs = JobManager(JobStore(default_db_path()))

# Gauge читает значение в момент запроса /metrics, поэтому его не нужно обновлять вручную
for _state in ("queued", "running"):
    metrics.JOBS_ACTIVE.labels(state=_state).set_function(lambda s=_state: jobs.count(s))


@app.middleware("http")
async def track_requests(request: Request, call_next):
    if request.url.path == "/metrics":  # запросы самого Prometheus не считаем
        return await call_next(request)
    start = time.perf_counter()
    response = await call_next(request)
    # Шаблон маршрута (/jobs/{job_id}), а не реальный путь: иначе у каждой задачи был бы свой ряд
    route = request.scope.get("route")
    path = getattr(route, "path", None) or "other"
    metrics.HTTP_REQUESTS.labels(request.method, path, str(response.status_code)).inc()
    metrics.HTTP_DURATION.labels(request.method, path).observe(time.perf_counter() - start)
    return response


class DownloadRequest(BaseModel):
    url: str


def validate_url(url: str) -> None:
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or parsed.hostname not in ALLOWED_HOSTS:
        metrics.URLS_REJECTED.inc()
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


@app.get("/metrics", include_in_schema=False)
def prometheus_metrics() -> Response:
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


# Монтируем в самом конце: маршруты выше (/download, /jobs, /docs) проверяются раньше,
# а всё остальное (включая "/") отдаётся из app/static.
app.mount("/", StaticFiles(directory=Path(__file__).parent / "static", html=True), name="static")
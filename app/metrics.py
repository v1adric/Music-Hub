"""Метрики Prometheus: что считаем и как называем.

Имена: префикс сервиса, единицы в конце (_seconds), у счётчиков суффикс _total.
Labels (метки) делят одну метрику на ряды: status="done" и status="failed".
Метки должны принимать мало значений: нельзя класть в них id задачи, ссылку или имя файла.
"""
from prometheus_client import Counter, Gauge, Histogram

# --- задачи ---
JOBS_SUBMITTED = Counter("musichub_jobs_submitted_total", "Jobs accepted into the queue")
JOBS_FINISHED = Counter("musichub_jobs_finished_total", "Finished jobs by result", ["status"])
JOB_DURATION = Histogram(
    "musichub_job_duration_seconds",
    "Time a job spent downloading",
    ["status"],
    buckets=(10, 30, 60, 120, 300, 600, 1800, 3600),  # от 10 секунд до часа
)
# Gauge: значение, которое растёт и падает. Читается в момент запроса (см. main.py)
JOBS_ACTIVE = Gauge("musichub_jobs_active", "Jobs currently in a state", ["state"])

# --- защита ---
URLS_REJECTED = Counter("musichub_urls_rejected_total", "Links rejected by validation")

# --- HTTP (метод RED: Rate, Errors, Duration) ---
HTTP_REQUESTS = Counter(
    "musichub_http_requests_total", "HTTP requests", ["method", "path", "status"]
)
HTTP_DURATION = Histogram(
    "musichub_http_request_duration_seconds", "HTTP request duration", ["method", "path"]
)

# Создаём ряды заранее: график показывает 0, а не «нет данных», пока ничего не случилось
for _status in ("done", "failed"):
    JOBS_FINISHED.labels(status=_status)
    JOB_DURATION.labels(status=_status)
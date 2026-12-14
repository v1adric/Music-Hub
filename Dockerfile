FROM python:3.12-slim

# Логи сразу в stdout (видны в `docker logs`), без .pyc-мусора.
# Пути для музыки и архива читает app/downloader.py.
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    MUSIC_DIR=/music \
    DATA_DIR=/data \
    DB_PATH=/state/jobs.db

# ffmpeg для yt-dlp; curl и unzip нужны только чтобы поставить Deno
RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg ca-certificates curl unzip \
    && rm -rf /var/lib/apt/lists/*

# Deno: JS-рантайм, которым yt-dlp решает «челленджи» YouTube.
# uname -m даёт x86_64 или aarch64, что совпадает с именами релизов Deno.
ARG DENO_VERSION=2.9.9
RUN arch="$(uname -m)" \
    && curl -fsSL -o /tmp/deno.zip \
       "https://github.com/denoland/deno/releases/download/v${DENO_VERSION}/deno-${arch}-unknown-linux-gnu.zip" \
    && unzip /tmp/deno.zip -d /usr/local/bin \
    && rm /tmp/deno.zip \
    && deno --version

# Непривилегированный пользователь; папки создаём заранее и отдаём ему
RUN useradd --create-home --uid 1000 app \
    && mkdir -p /app /music /data /state \
    && chown app:app /app /music /data /state

WORKDIR /app

# Зависимости отдельным слоем: пока requirements.txt не менялся, слой берётся из кэша
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# yt-dlp ставим отдельно и последним из «тяжёлых» слоёв: он ломается чаще всего,
# и его удобно пересобирать (docker compose build --no-cache hub).
# Значение YTDLP_REFRESH меняет CI: оно сбрасывает кэш только этого слоя и всего после него.
ARG YTDLP_REFRESH=0
RUN pip install --no-cache-dir -U "yt-dlp[default]"

# Код приложения копируем в конце: он меняется чаще всего
COPY --chown=app:app app/ app/
COPY --chown=app:app config/ config/

USER app
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health')" || exit 1

# 0.0.0.0 внутри контейнера обязателен, иначе порт не пробросится наружу.
# Кто именно увидит порт снаружи, решает docker-compose.yml
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
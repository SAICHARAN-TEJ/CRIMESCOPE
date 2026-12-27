# ── Build stage ───────────────────────────────────────────────────────
FROM python:3.11-slim AS builder
WORKDIR /build
COPY pyproject.toml constraints.txt ./
COPY app ./app
RUN pip install --no-cache-dir --prefix=/install -c constraints.txt .
# The speech models ship with the image, so video never needs a download.
# On phone-quality recordings "small" gets a third fewer words wrong than "base".
RUN HF_HOME=/models PYTHONPATH=/install/lib/python3.11/site-packages python -c \
    "from faster_whisper import download_model; download_model('base'); download_model('small')" \
    && chmod -R a+rX /models

# ── Runtime stage ─────────────────────────────────────────────────────
FROM python:3.11-slim
RUN apt-get update \
    && apt-get upgrade -y \
    && apt-get install -y --no-install-recommends ffmpeg curl \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd -r crimescope && useradd -r -g crimescope crimescope

COPY --from=builder /install /usr/local
COPY --from=builder /models /models
ENV HF_HOME=/models HF_HUB_OFFLINE=1 PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1

# Owned by root: the running process cannot change its own code.
WORKDIR /opt/app
COPY . .
RUN chmod +x entrypoint.sh
USER crimescope

EXPOSE 8000
ENTRYPOINT ["/opt/app/entrypoint.sh"]

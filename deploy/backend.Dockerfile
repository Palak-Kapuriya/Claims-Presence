# syntax=docker/dockerfile:1
FROM python:3.12.12-slim-bookworm@sha256:593bd06efe90efa80dc4eee3948be7c0fde4134606dd40d8dd8dbcade98e669c
WORKDIR /app
ENV PYTHONPATH=/app/backend/src:/app PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 TMPDIR=/tmp
COPY backend/requirements.runtime.lock /app/backend/requirements.runtime.lock
RUN --mount=type=secret,id=proxy_ca,target=/run/secrets/proxy_ca \
    if [ -f /run/secrets/proxy_ca ]; then PIP_CERT=/run/secrets/proxy_ca pip install --no-cache-dir -r backend/requirements.runtime.lock; else pip install --no-cache-dir -r backend/requirements.runtime.lock; fi
COPY backend/src /app/backend/src
COPY rag /app/rag
COPY data /app/data
COPY scripts/budget_backup.py /app/scripts/budget_backup.py
RUN groupadd --gid 10001 claims && useradd --uid 10001 --gid claims --no-create-home claims \
    && chmod -R a=rX /app \
    && mkdir -p /state /app/.cache/rag && chown 10001:10001 /state
USER 10001:10001
EXPOSE 8000
STOPSIGNAL SIGTERM
HEALTHCHECK --interval=30s --timeout=3s --start-period=30s CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health/live', timeout=2)"
CMD ["python", "-m", "uvicorn", "claims_triage.main:app", "--host", "127.0.0.1", "--port", "8000", "--workers", "1", "--limit-concurrency", "12", "--timeout-keep-alive", "5", "--timeout-graceful-shutdown", "120", "--no-access-log"]

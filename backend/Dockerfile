FROM python:3.12-slim AS builder

ENV PATH="/opt/venv/bin:$PATH"
WORKDIR /build

RUN python -m venv /opt/venv
COPY pyproject.toml ./
COPY app ./app
RUN --mount=type=cache,target=/root/.cache/pip \
    pip install --timeout 120 --retries 5 .

FROM python:3.12-slim AS runtime

ENV PATH="/opt/venv/bin:$PATH" \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    RESUME_STORAGE_PATH=/app/var/resumes
WORKDIR /app

RUN groupadd --system --gid 10001 careerpilot \
    && useradd --system --uid 10001 --gid careerpilot --home-dir /app careerpilot \
    && mkdir -p /app/var/resumes \
    && chown -R careerpilot:careerpilot /app

COPY --from=builder --chown=careerpilot:careerpilot /opt/venv /opt/venv
COPY --chown=careerpilot:careerpilot alembic.ini ./
COPY --chown=careerpilot:careerpilot migrations ./migrations

USER 10001:10001
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/v1/health', timeout=3)"]

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]

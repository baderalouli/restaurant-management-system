# Restaurant Management System — backend API (Milestone 7)
# Build from the repository root:  docker compose build backend
# (compose sets the context to apps/backend.)
FROM python:3.12-slim

# postgresql-client provides pg_dump/pg_restore for backup/restore (M6).
RUN apt-get update \
    && apt-get install -y --no-install-recommends postgresql-client curl \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app
COPY alembic ./alembic
COPY alembic.ini .

# Backups live on a volume in compose; never bake data into the image.
RUN mkdir -p /data/backups && useradd --create-home rms \
    && chown -R rms:rms /app /data
USER rms

ENV BACKUP_DIR=/data/backups \
    PYTHONUNBUFFERED=1
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --retries=3 \
    CMD curl -fsS http://127.0.0.1:8000/api/health || exit 1

# Migrations run at container start, then the API. The dev seed is NEVER
# run automatically — create the first owner account explicitly.
CMD ["sh", "-c", "python -m alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port 8000"]

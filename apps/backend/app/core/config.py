import os


def _env_bool(name, default=False):
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.lower() in ("1", "true", "yes", "on")


class Settings:
    DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./rms.db")
    SECRET_KEY = os.getenv("SECRET_KEY", "dev-secret-change-me")
    ACCESS_TOKEN_EXPIRE_MINUTES = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "480"))
    RESTAURANT_NAME = os.getenv("RESTAURANT_NAME", "Restaurant Bader")
    CURRENCY = os.getenv("CURRENCY", "MAD")
    ALLOW_NEGATIVE_STOCK = _env_bool("ALLOW_NEGATIVE_STOCK", False)
    MAX_FAILED_LOGINS = 5
    LOCKOUT_MINUTES = 15

    # Milestone 6 — backup / notifications / real-time.
    # BACKUP_DIR is server-side only; it is never exposed through the API.
    BACKUP_DIR = os.getenv("BACKUP_DIR", "./backups")
    # Optional Fernet key (urlsafe base64, 32 bytes). When set, new backup
    # archives are encrypted at rest; the key itself is never stored in a
    # backup or returned by the API.
    BACKUP_ENCRYPTION_KEY = os.getenv("BACKUP_ENCRYPTION_KEY", "")
    # Background scheduler (scheduled backups + reservation/low-stock scans).
    # Tests disable it and call the scan functions directly.
    SCHEDULER_ENABLED = _env_bool("SCHEDULER_ENABLED", True)
    SCHEDULER_INTERVAL_SECONDS = int(os.getenv("SCHEDULER_INTERVAL_SECONDS", "60"))
    RESERVATION_REMINDER_LEAD_MINUTES = int(
        os.getenv("RESERVATION_REMINDER_LEAD_MINUTES", "60"))
    # How many persisted real-time events are kept for WebSocket resume.
    REALTIME_EVENT_RETENTION = int(os.getenv("REALTIME_EVENT_RETENTION", "1000"))


settings = Settings()

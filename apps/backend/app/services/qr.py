"""QR ordering: signed opaque tokens, settings, rate limiting.

Token format: ``qr_<random>.<hmac>`` where hmac = HMAC-SHA256(random part,
SECRET_KEY) truncated. Only SHA-256(token) is stored, so a database leak does
not reveal usable tokens and the URL carries no table/customer data.
Regenerating deactivates every previous token for that table.
"""
import hashlib
import hmac
import secrets
import time
from collections import defaultdict, deque
from datetime import datetime, timezone, timedelta

from app.core.config import settings
from app.models import AppSetting, TableQrToken

DEFAULT_SETTINGS = {
    "qr_ordering_enabled": "true",
    "qr_requires_staff_confirmation": "true",
    "qr_takeaway_enabled": "false",
    "qr_public_base_url": "",
}


def _sign(random_part: str) -> str:
    return hmac.new(settings.SECRET_KEY.encode(), random_part.encode(),
                    hashlib.sha256).hexdigest()[:32]


def generate_token() -> str:
    random_part = secrets.token_urlsafe(32)
    return f"qr_{random_part}.{_sign(random_part)}"


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def verify_signature(token: str) -> bool:
    if not token or not token.startswith("qr_") or "." not in token:
        return False
    random_part, _, sig = token[3:].rpartition(".")
    if not random_part or not sig:
        return False
    return hmac.compare_digest(sig, _sign(random_part))


def issue_token(db, table_id, kind, user_id=None, expires_in_days=None):
    """Deactivate previous tokens for the target, issue a fresh one.

    Returns (plaintext_token, row). Plaintext is shown once to the admin.
    """
    q = db.query(TableQrToken).filter(TableQrToken.kind == kind,
                                      TableQrToken.is_active.is_(True))
    if kind == "TABLE":
        q = q.filter(TableQrToken.table_id == table_id)
    for old in q.all():
        old.is_active = False
    plaintext = generate_token()
    expires = None
    if expires_in_days:
        expires = datetime.now(timezone.utc) + timedelta(days=expires_in_days)
    row = TableQrToken(table_id=table_id, kind=kind,
                       token_hash=token_hash(plaintext), is_active=True,
                       expires_at=expires, created_by=user_id)
    db.add(row)
    db.flush()
    return plaintext, row


def resolve_token(db, token):
    """Return the active token row or None (invalid/expired/disabled)."""
    if not verify_signature(token or ""):
        return None
    row = (db.query(TableQrToken)
           .filter_by(token_hash=token_hash(token), is_active=True).first())
    if row is None:
        return None
    if row.expires_at is not None:
        exp = row.expires_at
        if exp.tzinfo is None:
            exp = exp.replace(tzinfo=timezone.utc)
        if exp < datetime.now(timezone.utc):
            return None
    return row


def get_settings(db):
    stored = {s.key: s.value for s in db.query(AppSetting).all()}
    merged = {**DEFAULT_SETTINGS, **stored}
    return {
        "qr_ordering_enabled": merged["qr_ordering_enabled"] == "true",
        "qr_requires_staff_confirmation":
            merged["qr_requires_staff_confirmation"] == "true",
        "qr_takeaway_enabled": merged["qr_takeaway_enabled"] == "true",
        "qr_public_base_url": merged["qr_public_base_url"],
    }


def set_settings(db, values):
    for key, value in values.items():
        if key not in DEFAULT_SETTINGS:
            continue
        if isinstance(value, bool):
            value = "true" if value else "false"
        row = db.get(AppSetting, key)
        if row is None:
            db.add(AppSetting(key=key, value=str(value)))
        else:
            row.value = str(value)
    db.flush()
    return get_settings(db)


# --- simple in-memory rate limiter (per key, sliding window) ---
_hits = defaultdict(deque)


def rate_limited(key, limit=30, window_seconds=60):
    now = time.monotonic()
    bucket = _hits[key]
    while bucket and bucket[0] < now - window_seconds:
        bucket.popleft()
    if len(bucket) >= limit:
        return True
    bucket.append(now)
    return False

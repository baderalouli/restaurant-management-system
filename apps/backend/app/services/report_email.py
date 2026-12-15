"""Milestone 8 (deferred M5): scheduled sales-report e-mail.

Honesty rule: the simulated adapter writes a real ``.eml`` file to the
outbox directory and reports status ``SIMULATED`` — it never claims a
message was sent. ``SENT`` is returned only after ``smtplib`` actually
accepted the message.

Mode selection: ``REPORT_EMAIL_MODE`` env (``simulated``/``smtp``);
when unset, ``smtp`` if ``SMTP_HOST`` is configured, else ``simulated``.
Recipients/frequency/hour live in ``app_settings``.
"""
import os
import re
import smtplib
import uuid
from datetime import datetime, timezone
from email.message import EmailMessage
from pathlib import Path
from typing import Optional, Protocol

from app.core.config import settings
from app.models import AppSetting
from app.services import audit


class ReportEmailError(Exception):
    """Sending the report e-mail failed."""


def _setting(name, default=""):
    """Env wins over the import-time settings snapshot (tests monkeypatch)."""
    raw = os.getenv(name)
    if raw is not None:
        return raw
    return getattr(settings, name, default)


def email_mode() -> str:
    mode = str(_setting("REPORT_EMAIL_MODE", "") or "").strip().lower()
    if mode in ("simulated", "smtp"):
        return mode
    return "smtp" if str(_setting("SMTP_HOST", "") or "").strip() else "simulated"


# ---------------------------------------------------------------- adapters
class EmailAdapter(Protocol):
    def send(self, to, subject: str, body: str, attachment_name: str,
             attachment_bytes: bytes) -> dict: ...


def _build_message(to, subject, body, attachment_name, attachment_bytes,
                   sender):
    msg = EmailMessage()
    msg["From"] = sender
    msg["To"] = ", ".join(to)
    msg["Subject"] = subject
    msg.set_content(body)
    if attachment_name and attachment_bytes is not None:
        msg.add_attachment(attachment_bytes, maintype="text",
                           subtype="csv", filename=attachment_name)
    return msg


class SimulatedEmailAdapter:
    """Writes the message as a .eml file in the outbox; sends nothing."""

    def __init__(self, outbox_dir=None):
        self.outbox_dir = Path(outbox_dir or _setting(
            "REPORT_EMAIL_OUTBOX_DIR", "./outbox") or "./outbox")

    def send(self, to, subject, body, attachment_name, attachment_bytes):
        sender = str(_setting("SMTP_FROM", "") or "") or "rms@localhost"
        msg = _build_message(to, subject, body, attachment_name,
                             attachment_bytes, sender)
        self.outbox_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
        filename = f"report-{stamp}-{uuid.uuid4().hex[:8]}.eml"
        (self.outbox_dir / filename).write_bytes(msg.as_bytes())
        return {"status": "SIMULATED", "adapter": "simulated",
                "outbox_file": filename}


class SmtpEmailAdapter:
    def __init__(self, host=None, port=None, username=None, password=None,
                 sender=None, use_tls=None, timeout=None):
        self.host = host if host is not None else str(_setting("SMTP_HOST", ""))
        self.port = int(port if port is not None
                        else _setting("SMTP_PORT", 587) or 587)
        self.username = username if username is not None \
            else str(_setting("SMTP_USERNAME", ""))
        self.password = password if password is not None \
            else str(_setting("SMTP_PASSWORD", ""))
        self.sender = sender if sender is not None \
            else str(_setting("SMTP_FROM", ""))
        if use_tls is None:
            raw = _setting("SMTP_TLS", True)
            use_tls = raw if isinstance(raw, bool) \
                else str(raw).lower() in ("1", "true", "yes", "on")
        self.use_tls = bool(use_tls)
        self.timeout = float(timeout if timeout is not None
                             else _setting("SMTP_TIMEOUT_SECONDS", 15) or 15)

    def send(self, to, subject, body, attachment_name, attachment_bytes):
        if not self.host:
            raise ReportEmailError("SMTP_HOST is not configured")
        sender = self.sender or self.username or "rms@localhost"
        msg = _build_message(to, subject, body, attachment_name,
                             attachment_bytes, sender)
        try:
            with smtplib.SMTP(self.host, self.port,
                              timeout=self.timeout) as server:
                if self.use_tls:
                    server.starttls()
                if self.username:
                    server.login(self.username, self.password)
                server.send_message(msg)
        except Exception as exc:
            raise ReportEmailError(f"SMTP send failed: {exc}") from exc
        return {"status": "SENT", "adapter": "smtp", "outbox_file": None}


def get_email_adapter() -> EmailAdapter:
    return SmtpEmailAdapter() if email_mode() == "smtp" \
        else SimulatedEmailAdapter()


# ---------------------------------------------------------------- settings
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _stored(db):
    return {r.key: r.value for r in db.query(AppSetting).all()}


def _set(db, key, value):
    row = db.get(AppSetting, key)
    if row is None:
        db.add(AppSetting(key=key, value=str(value)))
    else:
        row.value = str(value)


def get_report_email_settings(db) -> dict:
    rows = _stored(db)
    recipients = [r.strip() for r in
                  rows.get("report_email_recipients", "").split(",")
                  if r.strip()]
    try:
        hour = int(rows.get("report_email_hour", "8"))
    except ValueError:
        hour = 8
    frequency = rows.get("report_email_frequency", "daily")
    return {
        "enabled": rows.get("report_email_enabled", "false") == "true",
        "recipients": recipients,
        "frequency": frequency if frequency in ("daily", "weekly") else "daily",
        "hour": hour if 0 <= hour <= 23 else 8,
        "mode": email_mode(),
        "last_sent_on": rows.get("report_email_last_sent_on") or None,
    }


def update_report_email_settings(db, values: dict) -> dict:
    """Persist a partial update. Raises ValueError on bad input."""
    for field, value in (values or {}).items():
        if value is None:
            continue
        if field == "enabled":
            _set(db, "report_email_enabled", "true" if value else "false")
        elif field == "recipients":
            if isinstance(value, str):
                value = [r.strip() for r in value.split(",") if r.strip()]
            recipients = [str(r).strip() for r in value if str(r).strip()]
            for recipient in recipients:
                if not _EMAIL_RE.match(recipient):
                    raise ValueError(f"Invalid email address: {recipient}")
            _set(db, "report_email_recipients", ",".join(recipients))
        elif field == "frequency":
            if value not in ("daily", "weekly"):
                raise ValueError("frequency must be 'daily' or 'weekly'")
            _set(db, "report_email_frequency", value)
        elif field == "hour":
            try:
                hour = int(value)
            except (TypeError, ValueError):
                raise ValueError("hour must be between 0 and 23")
            if not 0 <= hour <= 23:
                raise ValueError("hour must be between 0 and 23")
            _set(db, "report_email_hour", hour)
    db.flush()
    return get_report_email_settings(db)


# -------------------------------------------------------------------- send
def send_report_email(db, date_from=None, date_to=None, user_id=None,
                      adapter: Optional[EmailAdapter] = None) -> dict:
    """Build the sales CSV and send it. Caller commits.

    Raises ValueError when no recipient is configured and
    ReportEmailError when the adapter fails (audited either way).
    """
    config = get_report_email_settings(db)
    recipients = config["recipients"]
    if not recipients:
        raise ValueError("No report email recipients configured")
    # Lazy import: routes.reports owns the sales aggregation/CSV format.
    from app.api.routes.reports import sales_csv_bytes, sales_data
    data = sales_data(db, date_from, date_to)
    filename = (f"rapport-ventes-{data['date_from']}-"
                f"{data['date_to']}.csv")
    subject = (f"Rapport des ventes {data['date_from']} "
               f"au {data['date_to']}")
    body = "\n".join([
        subject,
        "",
        f"Commandes : {data['orders_count']}",
        f"Chiffre d'affaires : {data['revenue']}",
        f"TVA : {data['tax_total']}",
        f"Remises : {data['discount_total']}",
        f"Panier moyen : {data['average_order']}",
        "",
        "Le détail est joint en pièce jointe (CSV).",
    ])
    adapter = adapter or get_email_adapter()
    try:
        result = adapter.send(recipients, subject, body, filename,
                              sales_csv_bytes(data))
    except Exception as exc:
        audit(db, user_id, "report_email_failed", "report_email", None,
              {"error": str(exc), "recipients": recipients})
        db.flush()
        if isinstance(exc, ReportEmailError):
            raise
        raise ReportEmailError(str(exc)) from exc
    _set(db, "report_email_last_sent_on",
         datetime.now(timezone.utc).date().isoformat())
    audit(db, user_id, "report_email_sent", "report_email", None,
          {"status": result["status"], "adapter": result["adapter"],
           "recipients": recipients, "filename": filename,
           "outbox_file": result.get("outbox_file")})
    db.flush()
    return {"status": result["status"], "adapter": result["adapter"],
            "recipients": recipients, "filename": filename,
            "outbox_file": result.get("outbox_file")}


def report_email_due(db, now: Optional[datetime] = None) -> bool:
    """Daily: enabled, hour reached, not sent today. Weekly: Mondays."""
    config = get_report_email_settings(db)
    if not config["enabled"] or not config["recipients"]:
        return False
    now = now or datetime.now(timezone.utc)
    if now.hour < config["hour"]:
        return False
    if config["last_sent_on"] == now.date().isoformat():
        return False
    if config["frequency"] == "weekly" and now.weekday() != 0:
        return False
    return True

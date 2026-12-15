"""Milestone 8: thermal printer / cash drawer / barcode hardware layer.

Honesty rule: in ``simulated`` mode a job is recorded with status
``SIMULATED`` and is never reported as ``SENT``. In ``network`` mode the
ESC/POS payload is sent over a raw TCP socket (port 9100 by default);
any failure records a ``FAILED`` job with the error instead of raising
into the API layer, so the frontend always receives the job object.

Configuration lives in ``app_settings`` (editable from the UI):
``hardware_mode``, ``printer_host``, ``printer_port``,
``kitchen_printer_host``, ``kitchen_printer_port``, ``paper_width_mm``,
``cash_drawer_enabled``.
"""
import os
import re
import socket
from datetime import datetime, timezone
from decimal import Decimal
from typing import Optional, Protocol

from app.core.config import settings
from app.models import AppSetting, PrintJob
from app.schemas import money
from app.services import audit


class HardwareError(Exception):
    """A hardware operation failed (unreachable printer, bad config...)."""


# ---------------------------------------------------------------- adapters
class PrinterAdapter(Protocol):
    def print_text(self, text: str, *, cut: bool = True,
                   drawer: bool = False) -> None: ...


class CashDrawerAdapter(Protocol):
    def open_drawer(self) -> None: ...


class BarcodeScannerAdapter(Protocol):
    def scan(self, code: str) -> dict: ...


ESC_INIT = b"\x1b@"                       # ESC @  initialize printer
ESC_CUT = b"\x1dV\x00"                    # GS V 0 full cut
ESC_DRAWER_KICK = b"\x1bp\x00\x19\xfa"    # ESC p 0 25 250 drawer kick


def build_escpos(text: str, cut: bool = True, drawer: bool = False) -> bytes:
    """Encode receipt text as ESC/POS bytes.

    Text is encoded cp1252 (covers French accents on most thermal
    printers) with replacement for anything unrepresentable.
    """
    body = (text or "").replace("\r\n", "\n")
    if body and not body.endswith("\n"):
        body += "\n"
    out = bytearray(ESC_INIT)
    out += body.encode("cp1252", "replace")
    out += b"\n\n\n"  # feed so the cut does not clip the last lines
    if drawer:
        out += ESC_DRAWER_KICK
    if cut:
        out += ESC_CUT
    return bytes(out)


class SimulatedPrinter:
    """Records the payload instead of touching real hardware."""

    def __init__(self):
        self.last_text: Optional[str] = None
        self.last_bytes: Optional[bytes] = None

    def print_text(self, text: str, *, cut: bool = True,
                   drawer: bool = False) -> None:
        self.last_text = text
        self.last_bytes = build_escpos(text, cut=cut, drawer=drawer)


class SimulatedCashDrawer:
    def __init__(self):
        self.open_count = 0

    def open_drawer(self) -> None:
        self.open_count += 1


class SimulatedScanner:
    def scan(self, code: str) -> dict:
        return validate_barcode(code)


class EscPosNetworkPrinter:
    """Raw TCP ESC/POS printer (also kicks the drawer attached to it)."""

    def __init__(self, host: str, port: int = 9100,
                 timeout: Optional[float] = None):
        self.host = (host or "").strip()
        self.port = int(port)
        if timeout is None:
            raw = os.getenv("PRINTER_TIMEOUT_SECONDS")
            timeout = float(raw) if raw else settings.PRINTER_TIMEOUT_SECONDS
        self.timeout = float(timeout)

    def _send(self, payload: bytes) -> None:
        if not self.host:
            raise HardwareError("Printer host not configured")
        try:
            with socket.create_connection((self.host, self.port),
                                          timeout=self.timeout) as sock:
                sock.sendall(payload)
        except OSError as exc:
            raise HardwareError(
                f"Printer {self.host}:{self.port} unreachable: {exc}") from exc

    def print_text(self, text: str, *, cut: bool = True,
                   drawer: bool = False) -> None:
        self._send(build_escpos(text, cut=cut, drawer=drawer))

    def open_drawer(self) -> None:
        self._send(ESC_INIT + ESC_DRAWER_KICK)


# ----------------------------------------------------------------- barcode
_BARCODE_RE = re.compile(r"^[A-Za-z0-9]{4,64}$")


def _checksum_ok(digits: str, weights) -> bool:
    total = sum(int(d) * w for d, w in zip(digits[:-1], weights))
    return (10 - total % 10) % 10 == int(digits[-1])


def validate_barcode(code: str) -> dict:
    """Validate a scanned code.

    Raises ``ValueError`` for a bad format (not 4-64 alphanumeric chars).
    Pure-digit codes of length 13/8/12 are treated as EAN-13/EAN-8/UPC-A
    and their checksum is verified (``checksum_valid``). Any other
    alphanumeric code (internal references) is accepted with
    ``checksum_valid=False`` and ``format="INTERNAL"`` — a wrong checksum
    is reported, not rejected, so lookup can still answer 404.
    """
    cleaned = (code or "").strip()
    if not _BARCODE_RE.match(cleaned):
        raise ValueError("Invalid barcode format (4-64 alphanumeric characters)")
    fmt, checksum_valid = "INTERNAL", False
    if cleaned.isdigit():
        if len(cleaned) == 13:
            fmt = "EAN-13"
            checksum_valid = _checksum_ok(cleaned, [1, 3] * 6)
        elif len(cleaned) == 8:
            fmt = "EAN-8"
            checksum_valid = _checksum_ok(cleaned, [3, 1, 3, 1, 3, 1, 3])
        elif len(cleaned) == 12:
            fmt = "UPC-A"
            checksum_valid = _checksum_ok(cleaned, [3, 1] * 6)
    return {"code": cleaned, "format": fmt, "checksum_valid": checksum_valid}


# ------------------------------------------------------------------ config
# app_settings key -> (output field, default)
_CONFIG_KEYS = {
    "hardware_mode": ("mode", "simulated"),
    "printer_host": ("printer_host", ""),
    "printer_port": ("printer_port", "9100"),
    "kitchen_printer_host": ("kitchen_printer_host", ""),
    "kitchen_printer_port": ("kitchen_printer_port", "9100"),
    "paper_width_mm": ("paper_width_mm", "80"),
    "cash_drawer_enabled": ("cash_drawer_enabled", "false"),
}
_FIELD_TO_KEY = {field: key for key, (field, _d) in _CONFIG_KEYS.items()}


def _stored(db):
    return {r.key: r.value for r in db.query(AppSetting).all()}


def get_hardware_config(db) -> dict:
    rows = _stored(db)
    raw = {field: rows.get(key, default)
           for key, (field, default) in _CONFIG_KEYS.items()}

    def _int(value, default):
        try:
            return int(value)
        except (TypeError, ValueError):
            return default

    mode = raw["mode"] if raw["mode"] in ("simulated", "network") else "simulated"
    width = _int(raw["paper_width_mm"], 80)
    return {
        "mode": mode,
        "printer_host": raw["printer_host"] or "",
        "printer_port": _int(raw["printer_port"], 9100),
        "kitchen_printer_host": raw["kitchen_printer_host"] or "",
        "kitchen_printer_port": _int(raw["kitchen_printer_port"], 9100),
        "paper_width_mm": width if width in (58, 80) else 80,
        "cash_drawer_enabled": raw["cash_drawer_enabled"] == "true",
    }


def update_hardware_config(db, values: dict) -> dict:
    """Validate + persist a partial config update. Raises ValueError."""
    cleaned = {}
    for field, value in (values or {}).items():
        if value is None or field not in _FIELD_TO_KEY:
            continue
        if field == "mode":
            if value not in ("simulated", "network"):
                raise ValueError("mode must be 'simulated' or 'network'")
            cleaned[field] = value
        elif field in ("printer_port", "kitchen_printer_port"):
            try:
                port = int(value)
            except (TypeError, ValueError):
                raise ValueError(f"{field} must be an integer")
            if not 1 <= port <= 65535:
                raise ValueError(f"{field} must be between 1 and 65535")
            cleaned[field] = str(port)
        elif field == "paper_width_mm":
            try:
                width = int(value)
            except (TypeError, ValueError):
                raise ValueError("paper_width_mm must be 58 or 80")
            if width not in (58, 80):
                raise ValueError("paper_width_mm must be 58 or 80")
            cleaned[field] = str(width)
        elif field in ("printer_host", "kitchen_printer_host"):
            host = str(value).strip()
            if len(host) > 255 or any(c.isspace() for c in host):
                raise ValueError(f"{field} is not a valid host")
            cleaned[field] = host
        elif field == "cash_drawer_enabled":
            cleaned[field] = "true" if value else "false"
    for field, stored in cleaned.items():
        key = _FIELD_TO_KEY[field]
        row = db.get(AppSetting, key)
        if row is None:
            db.add(AppSetting(key=key, value=stored))
        else:
            row.value = stored
    db.flush()
    return get_hardware_config(db)


def width_chars(paper_width_mm: int) -> int:
    return 32 if int(paper_width_mm) == 58 else 42


# --------------------------------------------------------------- rendering
def _line(left: str, right: str, width: int) -> str:
    left, right = str(left), str(right)
    if len(left) + 1 + len(right) > width:
        left = left[:max(width - len(right) - 1, 0)]
    return left + " " * max(width - len(left) - len(right), 1) + right


def _center(text: str, width: int) -> str:
    return str(text)[:width].center(width).rstrip()


def render_receipt_text(order, restaurant: dict, width: int = 42) -> str:
    currency = restaurant.get("currency") or settings.CURRENCY
    lines = [_center(restaurant.get("name") or settings.RESTAURANT_NAME, width)]
    for key in ("address", "phone", "email"):
        if restaurant.get(key):
            lines.append(_center(restaurant[key], width))
    lines.append("-" * width)
    lines.append(_line(f"Commande {order.order_number}", order.status, width))
    if order.created_at:
        lines.append(order.created_at.strftime("%d/%m/%Y %H:%M"))
    if getattr(order, "table_number", None):
        lines.append(f"Table : {order.table_number}")
    if getattr(order, "customer_name", None):
        lines.append(f"Client : {order.customer_name}")
    lines.append("-" * width)
    for item in order.items:
        lines.append(_line(f"{item.quantity} x {item.product_name}",
                           money(item.line_total), width))
        if getattr(item, "note", None):
            lines.append(f"   ({item.note})")
    lines.append("-" * width)
    lines.append(_line("Sous-total", money(order.subtotal), width))
    lines.append(_line("TVA", money(order.tax_total), width))
    if Decimal(str(order.discount_total or 0)) > 0:
        lines.append(_line("Remise", f"-{money(order.discount_total)}", width))
    if Decimal(str(getattr(order, "delivery_fee", 0) or 0)) > 0:
        lines.append(_line("Livraison", money(order.delivery_fee), width))
    lines.append(_line("TOTAL", f"{money(order.total)} {currency}", width))
    lines.append(_line("Paye", f"{money(order.amount_paid)} {currency}", width))
    lines.append(_line("Paiement", order.payment_status, width))
    if restaurant.get("receipt_footer"):
        lines.append("-" * width)
        lines.append(_center(restaurant["receipt_footer"], width))
    return "\n".join(lines) + "\n"


def render_kitchen_text(order, width: int = 42) -> str:
    lines = [_center("CUISINE", width), "-" * width,
             f"Commande {order.order_number}"]
    if order.created_at:
        lines.append(order.created_at.strftime("%d/%m/%Y %H:%M"))
    if getattr(order, "table_number", None):
        lines.append(f"Table : {order.table_number}")
    if getattr(order, "customer_name", None):
        lines.append(f"Client : {order.customer_name}")
    lines.append("-" * width)
    for item in order.items:
        lines.append(f"{item.quantity} x {item.product_name}"[:width])
        if getattr(item, "note", None):
            lines.append(f"   >> {item.note}"[:width])
    lines.append("-" * width)
    return "\n".join(lines) + "\n"


def render_test_text(target: str, restaurant: dict, width: int = 42) -> str:
    label = "cuisine" if target == "kitchen" else "caisse"
    return "\n".join([
        _center(restaurant.get("name") or settings.RESTAURANT_NAME, width),
        "-" * width,
        _center(f"Test impression ({label})", width),
        _center(datetime.now(timezone.utc).strftime("%d/%m/%Y %H:%M:%S"), width),
        "-" * width,
    ]) + "\n"


# -------------------------------------------------------------------- jobs
def job_out(job) -> dict:
    return {"id": job.id, "kind": job.kind, "target": job.target,
            "status": job.status, "order_id": job.order_id,
            "payload_text": job.payload_text, "error": job.error,
            "created_by": job.created_by,
            "created_at": job.created_at.isoformat() if job.created_at else None,
            "sent_at": job.sent_at.isoformat() if job.sent_at else None}


def _printer_for(config: dict, target: str):
    if target == "kitchen":
        return config["kitchen_printer_host"], config["kitchen_printer_port"]
    return config["printer_host"], config["printer_port"]


def create_print_job(db, *, kind: str, target: str, payload_text: str,
                     user_id=None, order_id=None, drawer: bool = False):
    """Execute (or simulate) one job and persist it. Caller commits.

    Never raises for hardware failures: the returned job carries
    status FAILED + error. Simulated mode yields status SIMULATED.
    """
    config = get_hardware_config(db)
    job = PrintJob(kind=kind, target=target, order_id=order_id,
                   payload_text=payload_text, created_by=user_id)
    if config["mode"] == "simulated":
        if drawer:
            SimulatedCashDrawer().open_drawer()
        else:
            SimulatedPrinter().print_text(payload_text)
        job.status = "SIMULATED"
    else:
        host, port = _printer_for(config, target)
        printer = EscPosNetworkPrinter(host, port)
        try:
            if drawer:
                printer.open_drawer()
            else:
                printer.print_text(payload_text)
            job.status = "SENT"
            job.sent_at = datetime.now(timezone.utc)
        except HardwareError as exc:
            job.status = "FAILED"
            job.error = str(exc)
    db.add(job)
    db.flush()
    action = "cash_drawer_opened" if kind == "CASH_DRAWER" else "print_job_created"
    audit(db, user_id, action, "print_job", job.id,
          {"kind": kind, "target": target, "status": job.status,
           "order_id": order_id, "mode": config["mode"]})
    db.flush()
    return job

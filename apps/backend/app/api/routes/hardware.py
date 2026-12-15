"""Milestone 8: printer / cash drawer / barcode endpoints.

Print endpoints always return the persisted job object (HTTP 200),
including FAILED jobs in network mode — the job carries the error, so
the frontend never has to parse an exception for a printer problem.
"""
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.deps import require_perm
from app.database.session import get_db
from app.models import Order, PrintJob, Product
from app.schemas import product_out
from app.services import audit
from app.services.hardware import (create_print_job, get_hardware_config,
                                   job_out, render_kitchen_text,
                                   render_receipt_text, render_test_text,
                                   update_hardware_config, validate_barcode,
                                   width_chars)
from app.services.setup import get_restaurant_profile

router = APIRouter(prefix="/api/hardware", tags=["hardware"])


class HardwareConfigIn(BaseModel):
    mode: Optional[str] = None
    printer_host: Optional[str] = None
    printer_port: Optional[int] = None
    kitchen_printer_host: Optional[str] = None
    kitchen_printer_port: Optional[int] = None
    paper_width_mm: Optional[int] = None
    cash_drawer_enabled: Optional[bool] = None


class TestPrintIn(BaseModel):
    target: str = "receipt"


class BarcodeLookupIn(BaseModel):
    code: str = Field(min_length=1, max_length=64)


def _recent_jobs(db, limit):
    return [job_out(j) for j in db.query(PrintJob)
            .order_by(PrintJob.id.desc()).limit(limit).all()]


@router.get("/status")
def status(db: Session = Depends(get_db),
           user=Depends(require_perm("hardware.view"))):
    config = get_hardware_config(db)
    return {
        "mode": config["mode"],
        "paper_width_mm": config["paper_width_mm"],
        "cash_drawer_enabled": config["cash_drawer_enabled"],
        "receipt_printer": {
            "host": config["printer_host"], "port": config["printer_port"],
            "configured": bool(config["printer_host"])},
        "kitchen_printer": {
            "host": config["kitchen_printer_host"],
            "port": config["kitchen_printer_port"],
            "configured": bool(config["kitchen_printer_host"])},
        "recent_jobs": _recent_jobs(db, 10),
    }


@router.get("/config")
def get_config(db: Session = Depends(get_db),
               user=Depends(require_perm("hardware.view"))):
    return get_hardware_config(db)


@router.put("/config")
def put_config(data: HardwareConfigIn, db: Session = Depends(get_db),
               user=Depends(require_perm("hardware.manage"))):
    try:
        config = update_hardware_config(
            db, data.model_dump(exclude_unset=True))
    except ValueError as exc:
        raise HTTPException(422, str(exc))
    audit(db, user.id, "hardware_config_updated", "hardware", None,
          {"mode": config["mode"],
           "paper_width_mm": config["paper_width_mm"],
           "cash_drawer_enabled": config["cash_drawer_enabled"]})
    db.commit()
    return config


@router.post("/test-print")
def test_print(data: TestPrintIn, db: Session = Depends(get_db),
               user=Depends(require_perm("hardware.print"))):
    if data.target not in ("receipt", "kitchen"):
        raise HTTPException(422, "target must be 'receipt' or 'kitchen'")
    config = get_hardware_config(db)
    text = render_test_text(data.target, get_restaurant_profile(db),
                            width_chars(config["paper_width_mm"]))
    job = create_print_job(db, kind="TEST", target=data.target,
                           payload_text=text, user_id=user.id)
    db.commit()
    db.refresh(job)
    return job_out(job)


def _order_or_404(db, order_id):
    order = db.get(Order, order_id)
    if not order:
        raise HTTPException(404, "Order not found")
    return order


@router.post("/orders/{order_id}/print-receipt")
def print_receipt(order_id: int, db: Session = Depends(get_db),
                  user=Depends(require_perm("hardware.print"))):
    order = _order_or_404(db, order_id)
    config = get_hardware_config(db)
    text = render_receipt_text(order, get_restaurant_profile(db),
                               width_chars(config["paper_width_mm"]))
    job = create_print_job(db, kind="RECEIPT", target="receipt",
                           payload_text=text, user_id=user.id,
                           order_id=order.id)
    db.commit()
    db.refresh(job)
    return job_out(job)


@router.post("/orders/{order_id}/print-kitchen")
def print_kitchen(order_id: int, db: Session = Depends(get_db),
                  user=Depends(require_perm("hardware.print"))):
    order = _order_or_404(db, order_id)
    config = get_hardware_config(db)
    text = render_kitchen_text(order, width_chars(config["paper_width_mm"]))
    job = create_print_job(db, kind="KITCHEN", target="kitchen",
                           payload_text=text, user_id=user.id,
                           order_id=order.id)
    db.commit()
    db.refresh(job)
    return job_out(job)


@router.post("/cash-drawer/open")
def open_cash_drawer(db: Session = Depends(get_db),
                     user=Depends(require_perm("hardware.manage"))):
    config = get_hardware_config(db)
    if not config["cash_drawer_enabled"]:
        raise HTTPException(409, "Cash drawer is disabled in hardware settings")
    job = create_print_job(db, kind="CASH_DRAWER", target="receipt",
                           payload_text="Ouverture tiroir-caisse\n",
                           user_id=user.id, drawer=True)
    db.commit()
    db.refresh(job)
    return job_out(job)


@router.get("/jobs")
def list_jobs(db: Session = Depends(get_db),
              user=Depends(require_perm("hardware.view"))):
    return _recent_jobs(db, 50)


@router.post("/barcode/lookup")
def barcode_lookup(data: BarcodeLookupIn, db: Session = Depends(get_db),
                   user=Depends(require_perm("hardware.view"))):
    try:
        result = validate_barcode(data.code)
    except ValueError as exc:
        raise HTTPException(422, str(exc))
    product = (db.query(Product)
               .filter(Product.barcode == result["code"],
                       Product.deleted_at.is_(None)).first())
    if not product:
        raise HTTPException(404, "No product with this barcode")
    return {"code": result["code"], "checksum_valid": result["checksum_valid"],
            "format": result["format"], "product": product_out(product)}

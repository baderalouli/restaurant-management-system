"""Milestone 8: report e-mail settings + send-now (reports.email)."""
from datetime import date
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.deps import require_perm
from app.database.session import get_db
from app.services import audit
from app.services.report_email import (ReportEmailError,
                                       get_report_email_settings,
                                       send_report_email,
                                       update_report_email_settings)

router = APIRouter(prefix="/api/reports", tags=["reports"])


class EmailSettingsIn(BaseModel):
    enabled: Optional[bool] = None
    recipients: Optional[List[str]] = None
    frequency: Optional[str] = None
    hour: Optional[int] = Field(default=None, ge=0, le=23)


class SendNowIn(BaseModel):
    date_from: Optional[date] = None
    date_to: Optional[date] = None


@router.get("/email-settings")
def get_email_settings(db: Session = Depends(get_db),
                       user=Depends(require_perm("reports.email"))):
    return get_report_email_settings(db)


@router.put("/email-settings")
def put_email_settings(data: EmailSettingsIn, db: Session = Depends(get_db),
                       user=Depends(require_perm("reports.email"))):
    try:
        result = update_report_email_settings(
            db, data.model_dump(exclude_unset=True))
    except ValueError as exc:
        raise HTTPException(422, str(exc))
    audit(db, user.id, "report_email_settings_updated", "report_email", None,
          {"enabled": result["enabled"], "frequency": result["frequency"],
           "hour": result["hour"], "recipients": result["recipients"]})
    db.commit()
    return result


@router.post("/email/send-now")
def send_now(data: SendNowIn = SendNowIn(), db: Session = Depends(get_db),
             user=Depends(require_perm("reports.email"))):
    try:
        result = send_report_email(db, data.date_from, data.date_to,
                                   user_id=user.id)
    except ValueError as exc:
        db.rollback()
        raise HTTPException(422, str(exc))
    except ReportEmailError as exc:
        db.commit()  # keep the report_email_failed audit row
        raise HTTPException(502, str(exc))
    db.commit()
    return result

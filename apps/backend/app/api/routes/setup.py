"""Milestone 8: first-run setup wizard + restaurant profile endpoints."""
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.deps import get_current_user, require_perm
from app.database.session import get_db
from app.services import audit
from app.services.setup import (AlreadyInitializedError, get_restaurant_profile,
                                initialize_system, setup_status,
                                update_restaurant_profile)

router = APIRouter(prefix="/api/setup", tags=["setup"])


class RestaurantIn(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    address: Optional[str] = None
    phone: Optional[str] = None
    email: Optional[str] = None
    currency: Optional[str] = None
    receipt_footer: Optional[str] = None


class RestaurantUpdateIn(BaseModel):
    name: Optional[str] = None
    address: Optional[str] = None
    phone: Optional[str] = None
    email: Optional[str] = None
    currency: Optional[str] = None
    receipt_footer: Optional[str] = None


class AdminIn(BaseModel):
    username: str = Field(min_length=3, max_length=80)
    full_name: Optional[str] = None
    password: str = Field(min_length=8)


class InitializeIn(BaseModel):
    restaurant: RestaurantIn
    admin: AdminIn


@router.get("/status")
def status(db: Session = Depends(get_db)):
    """Public: the wizard needs this before any account exists."""
    return setup_status(db)


@router.post("/initialize", status_code=201)
def initialize(data: InitializeIn, db: Session = Depends(get_db)):
    """Public, fresh installs only (409 once any user exists)."""
    try:
        user, profile = initialize_system(
            db, data.restaurant.model_dump(), data.admin.model_dump())
    except AlreadyInitializedError as exc:
        db.rollback()
        raise HTTPException(409, str(exc))
    except ValueError as exc:
        db.rollback()
        raise HTTPException(422, str(exc))
    db.commit()
    return {"ok": True, "username": user.username, "restaurant": profile}


@router.get("/restaurant")
def get_restaurant(db: Session = Depends(get_db),
                   user=Depends(get_current_user)):
    return get_restaurant_profile(db)


@router.put("/restaurant")
def put_restaurant(data: RestaurantUpdateIn, db: Session = Depends(get_db),
                   user=Depends(require_perm("restaurant.manage"))):
    try:
        profile = update_restaurant_profile(
            db, data.model_dump(exclude_unset=True))
    except ValueError as exc:
        raise HTTPException(422, str(exc))
    audit(db, user.id, "restaurant_profile_updated", "restaurant", None,
          {"name": profile["name"], "currency": profile["currency"]})
    db.commit()
    return profile

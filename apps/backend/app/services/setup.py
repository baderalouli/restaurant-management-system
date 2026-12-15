"""Milestone 8: first-run setup wizard + restaurant profile.

The profile lives in ``app_settings`` (``restaurant_name`` etc.) with
env fallbacks (``RESTAURANT_NAME`` / ``CURRENCY``). Initialization is
only possible on a fresh install (zero users): it creates every
permission + the 8 roles (same constants as the dev seed, but no demo
data and no demo users) and the first SUPER_ADMIN account.
"""
import re

from app.core.config import settings
from app.core.security import hash_password
from app.models import AppSetting, Permission, Role, User
from app.services import audit


class AlreadyInitializedError(Exception):
    """Raised when initialize_system is called on a non-fresh database."""


_PROFILE_KEYS = {
    "name": "restaurant_name",
    "address": "restaurant_address",
    "phone": "restaurant_phone",
    "email": "restaurant_email",
    "currency": "restaurant_currency",
    "receipt_footer": "restaurant_receipt_footer",
}
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _stored(db):
    return {r.key: r.value for r in db.query(AppSetting).all()}


def _set(db, key, value):
    row = db.get(AppSetting, key)
    if row is None:
        db.add(AppSetting(key=key, value=str(value)))
    else:
        row.value = str(value)


def get_restaurant_profile(db) -> dict:
    rows = _stored(db)
    return {
        "name": rows.get("restaurant_name") or settings.RESTAURANT_NAME,
        "address": rows.get("restaurant_address", ""),
        "phone": rows.get("restaurant_phone", ""),
        "email": rows.get("restaurant_email", ""),
        "currency": rows.get("restaurant_currency") or settings.CURRENCY,
        "receipt_footer": rows.get("restaurant_receipt_footer", ""),
    }


def update_restaurant_profile(db, values: dict) -> dict:
    """Persist a partial profile update. Raises ValueError on bad input."""
    for field, value in (values or {}).items():
        if value is None or field not in _PROFILE_KEYS:
            continue
        value = str(value).strip()
        if field == "name" and not value:
            raise ValueError("Restaurant name is required")
        if field == "currency":
            if not value or len(value) > 10:
                raise ValueError("Invalid currency")
            value = value.upper()
        if field == "email" and value and not _EMAIL_RE.match(value):
            raise ValueError("Invalid email")
        _set(db, _PROFILE_KEYS[field], value)
    db.flush()
    return get_restaurant_profile(db)


def setup_completed(db) -> bool:
    row = db.get(AppSetting, "setup_completed")
    return bool(row and row.value == "true")


def has_admin(db) -> bool:
    return any("SUPER_ADMIN" in u.role_names for u in db.query(User).all())


def setup_status(db) -> dict:
    user_count = db.query(User).count()
    return {
        # Fresh install only: an existing/seeded DB never needs setup,
        # even if the wizard flag was never set on it.
        "needs_setup": user_count == 0,
        "has_admin": has_admin(db),
        "setup_completed": setup_completed(db),
        "restaurant": get_restaurant_profile(db),
    }


def initialize_system(db, restaurant: dict, admin: dict):
    """Create roles/permissions + first admin + profile. Caller commits.

    Raises AlreadyInitializedError if any user already exists, and
    ValueError for invalid input. No demo data is created.
    """
    if db.query(User).count() > 0:
        raise AlreadyInitializedError("System already initialized")
    username = str(admin.get("username") or "").strip()
    password = admin.get("password") or ""
    if len(username) < 3:
        raise ValueError("Admin username must be at least 3 characters")
    if len(password) < 8:
        raise ValueError("Admin password must be at least 8 characters")
    if not str(restaurant.get("name") or "").strip():
        raise ValueError("Restaurant name is required")

    # Reuse the seed constants so RBAC matches a seeded database exactly.
    from app.seed import ALL, ROLE_PERMS

    perms = {}
    for name in ALL:
        perm = db.query(Permission).filter_by(name=name).first() \
            or Permission(name=name)
        db.add(perm)
        db.flush()
        perms[name] = perm
    roles = {}
    for role_name, perm_names in ROLE_PERMS.items():
        role = db.query(Role).filter_by(name=role_name).first() \
            or Role(name=role_name)
        db.add(role)
        db.flush()
        role.permissions = [perms[p] for p in perm_names]
        roles[role_name] = role

    user = User(username=username,
                full_name=str(admin.get("full_name") or "").strip(),
                password_hash=hash_password(password))
    user.roles = [roles["SUPER_ADMIN"]]
    db.add(user)
    db.flush()

    profile = update_restaurant_profile(db, restaurant)
    _set(db, "setup_completed", "true")
    audit(db, user.id, "system_initialized", "setup", user.id,
          {"username": username, "restaurant": profile["name"]})
    db.flush()
    return user, profile

from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session
import jwt as pyjwt

from app.database.session import get_db
from app.core.security import decode_token
from app.models import User, RevokedToken


def authenticate_token(db, token):
    """Validate a JWT and return the active user (HTTP + WebSocket auth)."""
    try:
        payload = decode_token(token)
    except pyjwt.PyJWTError:
        raise HTTPException(401, "Invalid token")
    if db.query(RevokedToken).filter_by(jti=payload.get("jti")).first():
        raise HTTPException(401, "Token revoked")
    try:
        user = db.get(User, int(payload["sub"]))
    except (KeyError, TypeError, ValueError):
        raise HTTPException(401, "Invalid token")
    if not user or not user.is_active:
        raise HTTPException(401, "User not found")
    return user, payload


def get_current_user(request: Request, db: Session = Depends(get_db)):
    auth = request.headers.get("Authorization", "")
    if not auth.startswith("Bearer "):
        raise HTTPException(401, "Missing bearer token")
    user, payload = authenticate_token(db, auth[7:])
    request.state.jti = payload.get("jti")
    request.state.token_exp = payload.get("exp")
    return user


def require_perm(perm):
    def dep(user=Depends(get_current_user)):
        if perm not in user.permission_names:
            raise HTTPException(403, f"Missing permission {perm}")
        return user
    return dep


def require_any_perm(*perms):
    def dep(user=Depends(get_current_user)):
        if not any(p in user.permission_names for p in perms):
            raise HTTPException(403, "Missing permission")
        return user
    return dep

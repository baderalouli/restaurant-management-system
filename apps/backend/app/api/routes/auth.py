from datetime import datetime, timedelta, timezone
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session
from app.database.session import get_db
from app.models import User, RevokedToken
from app.schemas import LoginIn, ChangePasswordIn, user_out
from app.core.security import verify_password, create_token, hash_password
from app.core.deps import get_current_user
from app.core.config import settings
from app.services import audit
router=APIRouter(prefix="/api/auth",tags=["auth"])
@router.post("/login")
def login(data:LoginIn,db:Session=Depends(get_db)):
    user=db.query(User).filter_by(username=data.username).first()
    now=datetime.now(timezone.utc)
    if user and user.locked_until:
        lu=user.locked_until if user.locked_until.tzinfo else user.locked_until.replace(tzinfo=timezone.utc)
        if lu>now:
            audit(db,user.id,"login_locked","user",user.id,{}); db.commit()
            raise HTTPException(423,"Account locked. Try again later.")  # 423 Locked, 15 min after 5 failures
    if not user or not verify_password(data.password,user.password_hash):
        if user:
            user.failed_attempts=(user.failed_attempts or 0)+1
            if user.failed_attempts>=settings.MAX_FAILED_LOGINS:
                user.locked_until=now+timedelta(minutes=settings.LOCKOUT_MINUTES)
            audit(db,user.id,"login_failed","user",user.id,{"failed_attempts":user.failed_attempts}); db.commit()
        else:
            audit(db,None,"login_failed","user",None,{"username":data.username}); db.commit()
        raise HTTPException(401,"Invalid credentials")
    user.failed_attempts=0; user.locked_until=None
    audit(db,user.id,"login_success","user",user.id,{}); db.commit()
    return {"access_token":create_token(user),"token_type":"bearer","user":user_out(user)}
@router.get("/me")
def me(user=Depends(get_current_user)): return user_out(user)
@router.post("/logout")
def logout(request:Request,user=Depends(get_current_user),db:Session=Depends(get_db)):
    jti=getattr(request.state,"jti",None)
    if jti and not db.query(RevokedToken).filter_by(jti=jti).first():
        exp=getattr(request.state,"token_exp",None)
        db.add(RevokedToken(jti=jti,expires_at=datetime.fromtimestamp(exp,timezone.utc) if exp else None)); db.commit()
    return {"ok":True}
@router.post("/change-password")
def change(data:ChangePasswordIn,user=Depends(get_current_user),db:Session=Depends(get_db)):
    if not verify_password(data.current_password,user.password_hash): raise HTTPException(401,"Current password incorrect")
    user.password_hash=hash_password(data.new_password); audit(db,user.id,"password_changed","user",user.id,{}); db.commit()
    return {"ok":True}

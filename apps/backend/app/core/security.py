import uuid
from datetime import datetime, timedelta, timezone
import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError, InvalidHashError
from app.core.config import settings
ph=PasswordHasher()  # Argon2id by default in argon2-cffi
def hash_password(p): return ph.hash(p)
def verify_password(p,h):
    try: return ph.verify(h,p)
    except (VerifyMismatchError,InvalidHashError,Exception): return False
def create_token(user):
    exp=datetime.now(timezone.utc)+timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    payload={"sub":str(user.id),"username":user.username,"jti":str(uuid.uuid4()),"exp":exp,"iat":datetime.now(timezone.utc)}
    return jwt.encode(payload,settings.SECRET_KEY,algorithm="HS256")  # PyJWT
def decode_token(token):
    return jwt.decode(token,settings.SECRET_KEY,algorithms=["HS256"])

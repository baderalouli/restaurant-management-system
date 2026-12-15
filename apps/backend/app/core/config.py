import os
class Settings:
    DATABASE_URL=os.getenv("DATABASE_URL","sqlite:///./rms.db")
    SECRET_KEY=os.getenv("SECRET_KEY","dev-secret-change-me")
    ACCESS_TOKEN_EXPIRE_MINUTES=int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES","480"))
    RESTAURANT_NAME=os.getenv("RESTAURANT_NAME","Restaurant Bader")
    CURRENCY=os.getenv("CURRENCY","MAD")
    MAX_FAILED_LOGINS=5
    LOCKOUT_MINUTES=15
settings=Settings()

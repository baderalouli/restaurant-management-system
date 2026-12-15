from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.database.base import Base
from app.database.session import engine
import app.models  # noqa
from app.api.routes import auth, products, orders, payments, dashboard, audit, tables, inventory, qr, operations, reports
@asynccontextmanager
async def lifespan(app):
    Base.metadata.create_all(bind=engine); yield
app=FastAPI(title="Restaurant Management System API",version="0.6.0",lifespan=lifespan)
app.add_middleware(CORSMiddleware,allow_origins=["*"],allow_credentials=True,allow_methods=["*"],allow_headers=["*"])
@app.get("/api/health")
def health(): return {"status":"ok"}
for r in (auth.router,products.router,orders.router,payments.router,dashboard.router,audit.router,tables.router,inventory.router,qr.router,operations.router,reports.router):
    app.include_router(r)

import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import settings
from app.database.base import Base
from app.database.session import engine
import app.models  # noqa
from app.api.routes import (auth, products, orders, payments, dashboard, audit,
                            tables, inventory, qr, operations, reports,
                            notifications, backups, realtime, hardware,
                            setup, report_email, tasks)
from app.services.scheduler import scheduler_loop

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app):
    Base.metadata.create_all(bind=engine)
    task = None
    if settings.SCHEDULER_ENABLED:
        task = asyncio.create_task(scheduler_loop())
    try:
        yield
    finally:
        if task is not None:
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass


app = FastAPI(title="Restaurant Management System API", version="0.8.0",
              lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_credentials=True,
                   allow_methods=["*"], allow_headers=["*"])


@app.get("/api/health")
def health():
    return {"status": "ok", "version": "0.8.0"}


for r in (auth.router, products.router, orders.router, payments.router,
          dashboard.router, audit.router, tables.router, inventory.router,
          qr.router, operations.router, reports.router,
          notifications.router, backups.router, realtime.router,
          hardware.router, setup.router, report_email.router,
          tasks.router):
    app.include_router(r)

"""Application entry point with scheduled refresh."""

import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from apscheduler.schedulers.asyncio import AsyncIOScheduler

from src.api.routes import router
from src.api.refresh import refresh_all
from src.config import REFRESH_INTERVAL_MINUTES, TRACKER_DB_PATH

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

scheduler = AsyncIOScheduler()


async def scheduled_refresh():
    try:
        count = await refresh_all(TRACKER_DB_PATH)
        logger.info("Scheduled refresh: %d new items", count)
    except Exception:
        logger.exception("Scheduled refresh failed")


@asynccontextmanager
async def lifespan(app: FastAPI):
    scheduler.add_job(
        scheduled_refresh,
        "interval",
        minutes=REFRESH_INTERVAL_MINUTES,
        id="refresh",
    )
    scheduler.start()
    logger.info("Scheduler started (every %d min)", REFRESH_INTERVAL_MINUTES)
    asyncio.ensure_future(scheduled_refresh())
    yield
    scheduler.shutdown()
    logger.info("Scheduler stopped")


app = FastAPI(title="Kernel Tracker", lifespan=lifespan)
app.include_router(router)
app.mount("/static", StaticFiles(directory="static"), name="static")


@app.get("/")
async def index():
    return FileResponse("static/index.html")

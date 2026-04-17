"""FastAPI REST API routes."""

from dataclasses import asdict
from typing import Optional

from fastapi import APIRouter, Query

from src.store.db import (
    connect, init_db, query_activities,
    count_activities, get_stats,
)
from src.api import refresh as refresh_mod
from src.config import TRACKER_DB_PATH

router = APIRouter(prefix="/api")

DB_PATH = TRACKER_DB_PATH


def _get_conn():
    conn = connect(DB_PATH)
    init_db(conn)
    return conn


@router.get("/activities")
def list_activities(
    subsystem: Optional[str] = Query(None, pattern="^(mm|cxl)$"),
    source: Optional[str] = Query(None, pattern="^(lore|git)$"),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
):
    conn = _get_conn()
    try:
        activities = query_activities(conn, subsystem, source, limit, offset)
        total = count_activities(conn, subsystem, source)
        return {
            "items": [asdict(a) for a in activities],
            "total": total,
            "limit": limit,
            "offset": offset,
        }
    finally:
        conn.close()


@router.get("/stats")
def statistics():
    conn = _get_conn()
    try:
        return get_stats(conn)
    finally:
        conn.close()


@router.post("/refresh")
async def refresh():
    count = await refresh_mod.refresh_all(DB_PATH)
    return {"inserted": count}

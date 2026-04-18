"""FastAPI REST API routes."""

from dataclasses import asdict
from typing import Optional

from fastapi import APIRouter, Query

from src.store.db import (
    connect, init_db, query_activities,
    count_activities, get_stats,
    search_activities, count_search_activities,
)
from src.api import refresh as refresh_mod
from src.config import TRACKER_DB_PATH
from src.store.topics import (
    list_topics, count_topics, get_topic_detail, list_hot_topics, list_changed_topics,
    create_subscription, list_subscriptions, build_digest_for_subscription, save_digest,
)

router = APIRouter(prefix="/api")

DB_PATH = TRACKER_DB_PATH


def _get_conn():
    conn = connect(DB_PATH)
    init_db(conn)
    return conn


@router.get("/activities")
def list_activities(
    q: Optional[str] = Query(None, min_length=1),
    subsystem: Optional[str] = Query(None, pattern="^(mm|cxl)$"),
    source: Optional[str] = Query(None, pattern="^(lore|git)$"),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
):
    conn = _get_conn()
    try:
        if q:
            activities = search_activities(
                conn, q, subsystem, source, limit, offset,
            )
            total = count_search_activities(conn, q, subsystem, source)
        else:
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


@router.get("/topics")
def topics(
    subsystem: Optional[str] = Query(None, pattern="^(mm|cxl)$"),
    status: Optional[str] = Query(None),
    q: Optional[str] = Query(None, min_length=1),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
):
    conn = _get_conn()
    try:
        items = list_topics(
            conn, subsystem=subsystem, status=status, q=q, limit=limit, offset=offset,
        )
        total = count_topics(conn, subsystem=subsystem, q=q)
        return {"items": items, "total": total, "limit": limit, "offset": offset}
    finally:
        conn.close()


@router.get("/topics/hot")
def hot_topics(limit: int = Query(10, ge=1, le=100)):
    conn = _get_conn()
    try:
        return {"items": list_hot_topics(conn, limit=limit)}
    finally:
        conn.close()


@router.get("/topics/changed")
def changed_topics(
    since: str = Query(...),
    limit: int = Query(50, ge=1, le=200),
):
    conn = _get_conn()
    try:
        return {"items": list_changed_topics(conn, since=since, limit=limit)}
    finally:
        conn.close()


@router.get("/topics/{topic_id}")
def topic_detail(topic_id: int):
    conn = _get_conn()
    try:
        topic = get_topic_detail(conn, topic_id)
        if topic is None:
            return {"item": None}
        return {"item": topic}
    finally:
        conn.close()


@router.get("/subscriptions")
def subscriptions():
    conn = _get_conn()
    try:
        return {"items": list_subscriptions(conn)}
    finally:
        conn.close()


@router.post("/subscriptions")
def subscription_create(payload: dict):
    conn = _get_conn()
    try:
        item = create_subscription(conn, payload)
        return {"item": item}
    finally:
        conn.close()


@router.post("/subscriptions/{sub_id}/digest")
def subscription_digest(sub_id: int, hours: int = Query(24 * 7, ge=1, le=24 * 30)):
    conn = _get_conn()
    try:
        subs = [s for s in list_subscriptions(conn) if s["id"] == sub_id]
        if not subs:
            return {"item": None}
        content = build_digest_for_subscription(conn, subs[0], hours=hours)
        item = save_digest(conn, sub_id, hours, content)
        return {"item": item}
    finally:
        conn.close()

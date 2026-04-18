"""Data refresh: fetch, parse, and store in one pipeline."""

import logging

from src.fetcher.lore import fetch_all_lore_messages
from src.fetcher.git import fetch_all_kernel_logs
from src.parser.feed import parse_lore_messages
from src.parser.commit import parse_kernel_log
from src.store.db import Activity, connect, init_db, insert_many
from src.store.topics import (
    ingest_git_topics, ingest_lore_topics, backfill_missing_topic_links,
)
from src.api import notify

logger = logging.getLogger(__name__)


async def refresh_all(db_path: str = "tracker.db") -> int:
    """Fetch from all sources, parse, and store. Returns count of new items."""
    conn = connect(db_path)
    init_db(conn)
    try:
        new_items: list[Activity] = []
        changed_topics: set[int] = set()
        lore_items, lore_topics = await _refresh_lore(conn)
        kernel_items, kernel_topics = await _refresh_kernel(conn)
        new_items.extend(lore_items)
        new_items.extend(kernel_items)
        changed_topics.update(lore_topics)
        changed_topics.update(kernel_topics)
        backfill_missing_topic_links(conn)
        await notify.send_new_activity_notifications(new_items)
        await notify.send_topic_notifications(conn, sorted(changed_topics))
        return len(new_items)
    finally:
        conn.close()


async def _refresh_lore(conn) -> tuple[list[Activity], list[int]]:
    try:
        messages = await fetch_all_lore_messages()
        out: list[Activity] = []
        changed_topics: set[int] = set()
        for subsystem, msgs in messages.items():
            activities = parse_lore_messages(msgs, subsystem)
            _, added = insert_many(conn, activities)
            out.extend(added)
            changed_topics.update(ingest_lore_topics(conn, subsystem, msgs, added))
        return out, sorted(changed_topics)
    except Exception:
        logger.exception("Lore refresh failed")
        return [], []


async def _refresh_kernel(conn) -> tuple[list[Activity], list[int]]:
    try:
        logs = await fetch_all_kernel_logs()
        out: list[Activity] = []
        changed_topics: set[int] = set()
        for subsystem, lines in logs.items():
            activities = parse_kernel_log(lines, subsystem)
            _, added = insert_many(conn, activities)
            out.extend(added)
            changed_topics.update(ingest_git_topics(conn, subsystem, added))
        return out, sorted(changed_topics)
    except Exception:
        logger.exception("Kernel git refresh failed")
        return [], []

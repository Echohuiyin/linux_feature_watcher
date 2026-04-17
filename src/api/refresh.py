"""Data refresh: fetch, parse, and store in one pipeline."""

import logging

from src.fetcher.lore import fetch_all_lore_messages
from src.fetcher.git import fetch_all_kernel_logs
from src.parser.feed import parse_lore_messages
from src.parser.commit import parse_kernel_log
from src.store.db import Activity, connect, init_db, insert_many
from src.api import notify

logger = logging.getLogger(__name__)


async def refresh_all(db_path: str = "tracker.db") -> int:
    """Fetch from all sources, parse, and store. Returns count of new items."""
    conn = connect(db_path)
    init_db(conn)
    try:
        new_items: list[Activity] = []
        new_items.extend(await _refresh_lore(conn))
        new_items.extend(await _refresh_kernel(conn))
        await notify.send_new_activity_notifications(new_items)
        return len(new_items)
    finally:
        conn.close()


async def _refresh_lore(conn) -> list[Activity]:
    try:
        messages = await fetch_all_lore_messages()
        out: list[Activity] = []
        for subsystem, msgs in messages.items():
            activities = parse_lore_messages(msgs, subsystem)
            _, added = insert_many(conn, activities)
            out.extend(added)
        return out
    except Exception:
        logger.exception("Lore refresh failed")
        return []


async def _refresh_kernel(conn) -> list[Activity]:
    try:
        logs = await fetch_all_kernel_logs()
        out: list[Activity] = []
        for subsystem, lines in logs.items():
            activities = parse_kernel_log(lines, subsystem)
            _, added = insert_many(conn, activities)
            out.extend(added)
        return out
    except Exception:
        logger.exception("Kernel git refresh failed")
        return []

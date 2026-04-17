"""Data refresh: fetch, parse, and store in one pipeline."""

import logging

from src.fetcher.lore import fetch_all_lore_messages
from src.fetcher.git import fetch_all_kernel_logs
from src.parser.feed import parse_lore_messages
from src.parser.commit import parse_kernel_log
from src.store.db import connect, init_db, insert_many

logger = logging.getLogger(__name__)


async def refresh_all(db_path: str = "tracker.db") -> int:
    """Fetch from all sources, parse, and store. Returns count of new items."""
    conn = connect(db_path)
    init_db(conn)
    try:
        count = 0
        count += await _refresh_lore(conn)
        count += await _refresh_kernel(conn)
        return count
    finally:
        conn.close()


async def _refresh_lore(conn) -> int:
    try:
        messages = await fetch_all_lore_messages()
        count = 0
        for subsystem, msgs in messages.items():
            activities = parse_lore_messages(msgs, subsystem)
            count += insert_many(conn, activities)
        return count
    except Exception:
        logger.exception("Lore refresh failed")
        return 0


async def _refresh_kernel(conn) -> int:
    try:
        logs = await fetch_all_kernel_logs()
        count = 0
        for subsystem, lines in logs.items():
            activities = parse_kernel_log(lines, subsystem)
            count += insert_many(conn, activities)
        return count
    except Exception:
        logger.exception("Kernel git refresh failed")
        return 0

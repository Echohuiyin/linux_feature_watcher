"""Data refresh: fetch, parse, and store in one pipeline."""

import httpx

from src.fetcher.lore import fetch_all_feeds
from src.fetcher.git import fetch_all_commits
from src.parser.feed import parse_feed
from src.parser.commit import parse_commits
from src.store.db import connect, init_db, insert_many


async def refresh_all(db_path: str = "tracker.db") -> int:
    """Fetch from all sources, parse, and store. Returns count of new items."""
    conn = connect(db_path)
    init_db(conn)
    try:
        count = 0
        async with httpx.AsyncClient() as client:
            count += await _refresh_lore(client, conn)
            count += await _refresh_git(client, conn)
        return count
    finally:
        conn.close()


async def _refresh_lore(client: httpx.AsyncClient, conn) -> int:
    feeds = await fetch_all_feeds(client)
    count = 0
    for subsystem, xml_text in feeds.items():
        activities = parse_feed(xml_text, subsystem)
        count += insert_many(conn, activities)
    return count


async def _refresh_git(client: httpx.AsyncClient, conn) -> int:
    all_commits = await fetch_all_commits(client)
    count = 0
    for subsystem, commits_json in all_commits.items():
        activities = parse_commits(commits_json, subsystem)
        count += insert_many(conn, activities)
    return count

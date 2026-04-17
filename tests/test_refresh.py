"""Tests for the refresh data pipeline."""

import sqlite3
import pytest
from unittest.mock import AsyncMock, patch

from src.api.refresh import refresh_all, _refresh_lore, _refresh_git
from src.store.db import connect, init_db, count_activities

SAMPLE_ATOM = """<?xml version="1.0" encoding="utf-8"?>
<feed xmlns="http://www.w3.org/2005/Atom">
  <entry>
    <title>mm: test patch</title>
    <author><name>tester</name></author>
    <link href="https://lore.kernel.org/test"/>
    <id>test-msg-001</id>
    <updated>2026-04-17T00:00:00Z</updated>
    <summary>A test</summary>
  </entry>
</feed>"""

SAMPLE_COMMITS = [
    {
        "sha": "aaa111",
        "commit": {
            "message": "mm: test commit",
            "author": {"name": "dev", "date": "2026-04-17T00:00:00Z"},
        },
        "html_url": "https://github.com/torvalds/linux/commit/aaa111",
    }
]


@pytest.mark.asyncio(loop_scope="function")
class TestRefreshLore:
    async def test_inserts_from_feeds(self, tmp_path):
        db_path = str(tmp_path / "test.db")
        conn = connect(db_path)
        init_db(conn)

        mock_client = AsyncMock()
        with patch("src.api.refresh.fetch_all_feeds",
                    AsyncMock(return_value={"mm": SAMPLE_ATOM})):
            count = await _refresh_lore(mock_client, conn)

        assert count == 1
        assert count_activities(conn) == 1
        conn.close()


@pytest.mark.asyncio(loop_scope="function")
class TestRefreshGit:
    async def test_inserts_from_commits(self, tmp_path):
        db_path = str(tmp_path / "test.db")
        conn = connect(db_path)
        init_db(conn)

        mock_client = AsyncMock()
        with patch("src.api.refresh.fetch_all_commits",
                    AsyncMock(return_value={"mm": SAMPLE_COMMITS})):
            count = await _refresh_git(mock_client, conn)

        assert count == 1
        assert count_activities(conn) == 1
        conn.close()


@pytest.mark.asyncio(loop_scope="function")
class TestRefreshAll:
    async def test_full_pipeline(self, tmp_path):
        db_path = str(tmp_path / "test.db")

        with patch("src.api.refresh.fetch_all_feeds",
                    AsyncMock(return_value={"mm": SAMPLE_ATOM})), \
             patch("src.api.refresh.fetch_all_commits",
                    AsyncMock(return_value={"cxl": SAMPLE_COMMITS})):
            count = await refresh_all(db_path)

        assert count == 2
        conn = connect(db_path)
        init_db(conn)
        assert count_activities(conn) == 2
        conn.close()

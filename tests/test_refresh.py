"""Tests for the refresh data pipeline."""

import pytest
from unittest.mock import AsyncMock, patch

from src.api.refresh import refresh_all, _refresh_lore, _refresh_kernel
from src.store.db import connect, init_db, count_activities

SAMPLE_LORE_MSGS = [
    {
        "message_id": "abc@test",
        "from": "dev@kernel.org",
        "subject": "[PATCH] mm: fix",
        "date": "Fri, 17 Apr 2026 10:00:00 +0000",
    }
]

SAMPLE_KERNEL_LINES = [
    "sha222|dev@kernel.org|mm: test commit|2026-04-17T00:00:00+00:00",
]


@pytest.mark.asyncio(loop_scope="function")
class TestRefreshLore:
    async def test_inserts_from_messages(self, tmp_path):
        db_path = str(tmp_path / "test.db")
        conn = connect(db_path)
        init_db(conn)

        with patch("src.api.refresh.fetch_all_lore_messages",
                    AsyncMock(return_value={"mm": SAMPLE_LORE_MSGS})):
            added, changed_topics = await _refresh_lore(conn)

        assert len(added) == 1
        assert changed_topics
        assert count_activities(conn) == 1
        conn.close()


@pytest.mark.asyncio(loop_scope="function")
class TestRefreshKernel:
    async def test_inserts_from_logs(self, tmp_path):
        db_path = str(tmp_path / "test.db")
        conn = connect(db_path)
        init_db(conn)

        with patch("src.api.refresh.fetch_all_kernel_logs",
                    AsyncMock(return_value={"mm": SAMPLE_KERNEL_LINES})):
            added, changed_topics = await _refresh_kernel(conn)

        assert len(added) == 1
        assert changed_topics
        assert count_activities(conn) == 1
        conn.close()


@pytest.mark.asyncio(loop_scope="function")
class TestRefreshAll:
    async def test_full_pipeline(self, tmp_path):
        db_path = str(tmp_path / "test.db")

        with patch("src.api.refresh.fetch_all_lore_messages",
                    AsyncMock(return_value={"mm": SAMPLE_LORE_MSGS})), \
             patch("src.api.refresh.fetch_all_kernel_logs",
                    AsyncMock(return_value={"cxl": SAMPLE_KERNEL_LINES})), \
             patch("src.api.refresh.notify.send_topic_notifications", AsyncMock()) as mock_topic_notify:
            count = await refresh_all(db_path)

        assert count == 2
        assert mock_topic_notify.await_count == 1
        conn = connect(db_path)
        init_db(conn)
        assert count_activities(conn) == 2
        conn.close()

    async def test_continues_when_lore_fails(self, tmp_path):
        db_path = str(tmp_path / "test.db")

        with patch("src.api.refresh.fetch_all_lore_messages",
                    AsyncMock(side_effect=RuntimeError("network"))), \
             patch("src.api.refresh.fetch_all_kernel_logs",
                    AsyncMock(return_value={"mm": SAMPLE_KERNEL_LINES})), \
             patch("src.api.refresh.notify.send_topic_notifications", AsyncMock()):
            count = await refresh_all(db_path)

        assert count == 1

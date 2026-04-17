"""Tests for notification helpers."""

import pytest
from unittest.mock import patch, AsyncMock, MagicMock

from src.store.db import Activity
from src.api import notify


def _sample() -> list[Activity]:
    return [
        Activity(
            source="lore", subsystem="mm", title="hello",
            author="a", date="2026-01-01", url="https://x", unique_id="u1",
            id=1,
        )
    ]


@pytest.mark.asyncio
async def test_webhook_skipped_when_no_url():
    with patch.object(notify, "NOTIFY_WEBHOOK_URL", ""):
        with patch("httpx.AsyncClient") as client_cls:
            await notify.send_new_activity_notifications(_sample())
            client_cls.assert_not_called()


@pytest.mark.asyncio
async def test_webhook_posts_json():
    mock_post = AsyncMock(return_value=MagicMock(raise_for_status=MagicMock()))
    mock_client = MagicMock()
    mock_client.post = mock_post
    mock_client.__aenter__ = AsyncMock(return_value=mock_client)
    mock_client.__aexit__ = AsyncMock(return_value=None)

    with patch.object(notify, "NOTIFY_WEBHOOK_URL", "https://hook.example/h"):
        with patch("httpx.AsyncClient", return_value=mock_client):
            await notify.send_new_activity_notifications(_sample())
    mock_post.assert_called_once()
    call_kw = mock_post.call_args[1]
    assert call_kw["json"]["event"] == "kernel_tracker_new"
    assert call_kw["json"]["count"] == 1


def test_smtp_skipped_when_no_host():
    with patch.object(notify, "NOTIFY_SMTP_HOST", ""):
        with patch.object(notify, "NOTIFY_MAIL_TO", "a@b.c"):
            notify._send_smtp_mail(_sample())  # noqa: SLF001


def test_smtp_sends_with_mock():
    with patch.object(notify, "NOTIFY_SMTP_HOST", "localhost"):
        with patch.object(notify, "NOTIFY_MAIL_TO", "to@example.com"):
            with patch.object(notify, "NOTIFY_SMTP_USER", ""):
                with patch.object(notify, "NOTIFY_SMTP_PASSWORD", ""):
                    mock_ctx = MagicMock()
                    mock_smtp = MagicMock()
                    mock_smtp.__enter__ = MagicMock(return_value=mock_ctx)
                    mock_smtp.__exit__ = MagicMock(return_value=False)
                    with patch("smtplib.SMTP", return_value=mock_smtp):
                        notify._send_smtp_mail(_sample())  # noqa: SLF001
                    mock_ctx.send_message.assert_called_once()

"""Optional webhook and SMTP notifications for new activities."""

import asyncio
import logging
import smtplib
from email.mime.text import MIMEText

import httpx

from src.store.db import Activity
from src.config import (
    NOTIFY_WEBHOOK_URL,
    NOTIFY_SMTP_HOST,
    NOTIFY_SMTP_PORT,
    NOTIFY_SMTP_USER,
    NOTIFY_SMTP_PASSWORD,
    NOTIFY_MAIL_FROM,
    NOTIFY_MAIL_TO,
)

logger = logging.getLogger(__name__)


def _payload_items(activities: list[Activity]) -> list[dict]:
    return [
        {
            "title": a.title,
            "url": a.url,
            "subsystem": a.subsystem,
            "source": a.source,
            "author": a.author,
            "date": a.date,
        }
        for a in activities
    ]


async def send_new_activity_notifications(activities: list[Activity]) -> None:
    if not activities:
        return
    results = await asyncio.gather(
        _post_webhook(activities),
        asyncio.to_thread(_send_smtp_mail, activities),
        return_exceptions=True,
    )
    for r in results:
        if isinstance(r, BaseException):
            logger.error("Notification task failed", exc_info=r)


async def _post_webhook(activities: list[Activity]) -> None:
    if not NOTIFY_WEBHOOK_URL:
        return
    body = {
        "event": "kernel_tracker_new",
        "count": len(activities),
        "items": _payload_items(activities),
    }
    async with httpx.AsyncClient(timeout=30.0) as client:
        r = await client.post(NOTIFY_WEBHOOK_URL, json=body)
        r.raise_for_status()


def _send_smtp_mail(activities: list[Activity]) -> None:
    if not NOTIFY_SMTP_HOST or not NOTIFY_MAIL_TO:
        return
    text_lines = [
        f"Kernel Tracker: {len(activities)} new entr(y/ies)",
        "",
    ]
    for a in activities:
        text_lines.append(f"- [{a.subsystem}/{a.source}] {a.title}")
        text_lines.append(f"  {a.url}")
    body = "\n".join(text_lines)
    msg = MIMEText(body, "plain", "utf-8")
    msg["Subject"] = f"[Kernel Tracker] {len(activities)} new activities"
    msg["From"] = NOTIFY_MAIL_FROM or NOTIFY_SMTP_USER or "tracker@localhost"
    msg["To"] = NOTIFY_MAIL_TO

    with smtplib.SMTP(NOTIFY_SMTP_HOST, NOTIFY_SMTP_PORT, timeout=60) as smtp:
        if NOTIFY_SMTP_USER and NOTIFY_SMTP_PASSWORD:
            smtp.starttls()
            smtp.login(NOTIFY_SMTP_USER, NOTIFY_SMTP_PASSWORD)
        smtp.send_message(msg)

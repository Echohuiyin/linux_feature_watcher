"""Optional webhook and SMTP notifications for new activities."""

import asyncio
import logging
import smtplib
import sqlite3
from email.mime.text import MIMEText

import httpx

from src.store.db import Activity
from src.store.topics import (
    list_subscriptions, get_topic_detail, build_digest_for_subscription, save_digest,
)
from src.config import (
    NOTIFY_WEBHOOK_URL,
    NOTIFY_SMTP_HOST,
    NOTIFY_SMTP_PORT,
    NOTIFY_SMTP_USER,
    NOTIFY_SMTP_PASSWORD,
    NOTIFY_MAIL_FROM,
    NOTIFY_MAIL_TO,
    TOPIC_ALERT_HEAT_THRESHOLD,
    DIGEST_DEFAULT_HOURS,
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


def _topic_payload(topic: dict) -> dict:
    return {
        "id": topic.get("id"),
        "title": topic.get("title"),
        "subsystem": topic.get("subsystem"),
        "status": topic.get("status"),
        "heat_score": topic.get("heat_score", 0),
        "controversy_score": topic.get("controversy_score", 0),
        "progress_score": topic.get("progress_score", 0),
        "event_count": topic.get("event_count", 0),
        "summary": topic.get("summary", ""),
    }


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


async def send_topic_notifications(conn: sqlite3.Connection, topic_ids: list[int]) -> None:
    if not topic_ids:
        return
    topics = []
    for tid in topic_ids:
        topic = get_topic_detail(conn, tid)
        if topic:
            topics.append(topic)
    if not topics:
        return
    high_heat = [t for t in topics if float(t.get("heat_score", 0)) >= TOPIC_ALERT_HEAT_THRESHOLD]
    if high_heat:
        await _post_topic_webhook(high_heat)
        await asyncio.to_thread(_send_topic_mail, high_heat)
    await _run_realtime_subscriptions(conn, topics)
    await _run_digest_subscriptions(conn)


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


async def _post_topic_webhook(topics: list[dict]) -> None:
    if not NOTIFY_WEBHOOK_URL:
        return
    body = {
        "event": "kernel_tracker_topic_alert",
        "count": len(topics),
        "topics": [_topic_payload(t) for t in topics],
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


def _send_topic_mail(topics: list[dict]) -> None:
    if not NOTIFY_SMTP_HOST or not NOTIFY_MAIL_TO:
        return
    lines = [f"Kernel Tracker: {len(topics)} hot topic alert", ""]
    for t in topics:
        lines.append(
            f"- [{t.get('subsystem')}] {t.get('title')} "
            f"(heat={float(t.get('heat_score', 0)):.1f})",
        )
        lines.append(f"  {t.get('summary', '')}")
    msg = MIMEText("\n".join(lines), "plain", "utf-8")
    msg["Subject"] = f"[Kernel Tracker] {len(topics)} hot topics"
    msg["From"] = NOTIFY_MAIL_FROM or NOTIFY_SMTP_USER or "tracker@localhost"
    msg["To"] = NOTIFY_MAIL_TO
    with smtplib.SMTP(NOTIFY_SMTP_HOST, NOTIFY_SMTP_PORT, timeout=60) as smtp:
        if NOTIFY_SMTP_USER and NOTIFY_SMTP_PASSWORD:
            smtp.starttls()
            smtp.login(NOTIFY_SMTP_USER, NOTIFY_SMTP_PASSWORD)
        smtp.send_message(msg)


async def _run_realtime_subscriptions(conn: sqlite3.Connection, topics: list[dict]) -> None:
    subs = list_subscriptions(conn)
    for sub in subs:
        if not sub.get("is_enabled"):
            continue
        if sub.get("cadence", "realtime") != "realtime":
            continue
        matched = [t for t in topics if _topic_match_subscription(t, sub)]
        if not matched:
            continue
        await _dispatch_subscription(sub, matched)


async def _run_digest_subscriptions(conn: sqlite3.Connection) -> None:
    subs = list_subscriptions(conn)
    for sub in subs:
        if not sub.get("is_enabled"):
            continue
        if sub.get("cadence") not in ("daily", "weekly"):
            continue
        hours = 24 if sub.get("cadence") == "daily" else DIGEST_DEFAULT_HOURS
        content = build_digest_for_subscription(conn, sub, hours=hours)
        digest = save_digest(conn, sub["id"], hours, content)
        await _dispatch_digest(sub, digest["content"])


def _topic_match_subscription(topic: dict, sub: dict) -> bool:
    if sub.get("subsystem") and topic.get("subsystem") != sub.get("subsystem"):
        return False
    if float(topic.get("heat_score", 0)) < float(sub.get("min_heat", 0)):
        return False
    if float(topic.get("controversy_score", 0)) < float(sub.get("min_controversy", 0)):
        return False
    if float(topic.get("progress_score", 0)) < float(sub.get("min_progress", 0)):
        return False
    kw = (sub.get("keyword") or "").strip().lower()
    if kw and kw not in (topic.get("title", "") + " " + topic.get("summary", "")).lower():
        return False
    return True


async def _dispatch_subscription(sub: dict, topics: list[dict]) -> None:
    if sub.get("channel") == "email":
        await asyncio.to_thread(_send_custom_mail, sub.get("target", NOTIFY_MAIL_TO), topics, "Subscription alert")
    else:
        await _post_custom_webhook(sub.get("target", NOTIFY_WEBHOOK_URL), topics, "subscription_alert")


async def _dispatch_digest(sub: dict, content: str) -> None:
    if sub.get("channel") == "email":
        await asyncio.to_thread(_send_digest_mail, sub.get("target", NOTIFY_MAIL_TO), content)
    else:
        await _post_custom_webhook(
            sub.get("target", NOTIFY_WEBHOOK_URL), [{"digest": content}], "subscription_digest",
        )


async def _post_custom_webhook(url: str, items: list[dict], event: str) -> None:
    if not url:
        return
    async with httpx.AsyncClient(timeout=30.0) as client:
        r = await client.post(url, json={"event": event, "count": len(items), "items": items})
        r.raise_for_status()


def _send_custom_mail(target: str, topics: list[dict], subject: str) -> None:
    if not NOTIFY_SMTP_HOST or not target:
        return
    lines = [f"{subject}: {len(topics)} topics", ""]
    for t in topics:
        lines.append(f"- [{t.get('subsystem')}] {t.get('title')}")
    msg = MIMEText("\n".join(lines), "plain", "utf-8")
    msg["Subject"] = f"[Kernel Tracker] {subject}"
    msg["From"] = NOTIFY_MAIL_FROM or NOTIFY_SMTP_USER or "tracker@localhost"
    msg["To"] = target
    with smtplib.SMTP(NOTIFY_SMTP_HOST, NOTIFY_SMTP_PORT, timeout=60) as smtp:
        if NOTIFY_SMTP_USER and NOTIFY_SMTP_PASSWORD:
            smtp.starttls()
            smtp.login(NOTIFY_SMTP_USER, NOTIFY_SMTP_PASSWORD)
        smtp.send_message(msg)


def _send_digest_mail(target: str, content: str) -> None:
    if not NOTIFY_SMTP_HOST or not target:
        return
    msg = MIMEText(content, "plain", "utf-8")
    msg["Subject"] = "[Kernel Tracker] Digest"
    msg["From"] = NOTIFY_MAIL_FROM or NOTIFY_SMTP_USER or "tracker@localhost"
    msg["To"] = target
    with smtplib.SMTP(NOTIFY_SMTP_HOST, NOTIFY_SMTP_PORT, timeout=60) as smtp:
        if NOTIFY_SMTP_USER and NOTIFY_SMTP_PASSWORD:
            smtp.starttls()
            smtp.login(NOTIFY_SMTP_USER, NOTIFY_SMTP_PASSWORD)
        smtp.send_message(msg)

"""Parse lore.kernel.org email message dicts into Activity objects.

Input: list of dicts with keys message_id, from, subject, date.
"""

from email.utils import parsedate_to_datetime

from src.store.db import Activity

LORE_URL_TEMPLATE = "https://lore.kernel.org/linux-{subsystem}/{mid}/"


def parse_lore_messages(
    messages: list[dict], subsystem: str,
) -> list[Activity]:
    return [
        _msg_to_activity(m, subsystem)
        for m in messages if m.get("message_id")
    ]


def _msg_to_activity(msg: dict, subsystem: str) -> Activity:
    mid = msg["message_id"]
    return Activity(
        source="lore",
        subsystem=subsystem,
        title=_clean_subject(msg.get("subject", "")),
        author=msg.get("from", "").strip(),
        date=_normalize_date(msg.get("date", "")),
        url=LORE_URL_TEMPLATE.format(subsystem=subsystem, mid=mid),
        summary="",
        unique_id=mid,
    )


def _clean_subject(subject: str) -> str:
    """Collapse whitespace (headers may have continuation lines)."""
    return " ".join(subject.split())


def _normalize_date(raw: str) -> str:
    """Convert RFC-2822 date to ISO-8601. Return empty string on failure."""
    if not raw:
        return ""
    try:
        dt = parsedate_to_datetime(raw)
        return dt.isoformat()
    except (TypeError, ValueError):
        return raw

"""Parse Atom feed XML from lore.kernel.org into Activity objects."""

import feedparser
from src.store.db import Activity


def parse_feed(xml_text: str, subsystem: str) -> list[Activity]:
    """Parse an Atom feed and return a list of Activity objects."""
    feed = feedparser.parse(xml_text)
    return [_entry_to_activity(entry, subsystem) for entry in feed.entries]


def _entry_to_activity(entry: dict, subsystem: str) -> Activity:
    return Activity(
        source="lore",
        subsystem=subsystem,
        title=_clean_title(getattr(entry, "title", "")),
        author=_extract_author(entry),
        date=_extract_date(entry),
        url=getattr(entry, "link", ""),
        summary=_extract_summary(entry),
        unique_id=_extract_message_id(entry),
    )


def _clean_title(title: str) -> str:
    return title.strip().replace("\n", " ")


def _extract_author(entry) -> str:
    if hasattr(entry, "author"):
        return entry.author
    if hasattr(entry, "authors") and entry.authors:
        return entry.authors[0].get("name", "unknown")
    return "unknown"


def _extract_date(entry) -> str:
    for field in ("updated", "published"):
        val = getattr(entry, field, None)
        if val:
            return val
    return ""


def _extract_summary(entry) -> str:
    summary = getattr(entry, "summary", "")
    if not summary:
        content = getattr(entry, "content", None)
        if content and len(content) > 0:
            summary = content[0].get("value", "")
    return summary[:500]


def _extract_message_id(entry) -> str:
    entry_id = getattr(entry, "id", "")
    if entry_id:
        return entry_id
    return getattr(entry, "link", "")

"""Tests for Atom feed parser."""

import pytest
from src.parser.feed import (
    parse_feed, _clean_title, _extract_author,
    _extract_date, _extract_summary, _extract_message_id,
)

SAMPLE_ATOM = """<?xml version="1.0" encoding="utf-8"?>
<feed xmlns="http://www.w3.org/2005/Atom">
  <title>linux-mm</title>
  <entry>
    <title>[PATCH] mm: fix page fault handling in mmap</title>
    <author><name>Alice Dev</name></author>
    <link href="https://lore.kernel.org/linux-mm/msg001"/>
    <id>msg001@lore</id>
    <updated>2026-04-17T10:00:00Z</updated>
    <summary>This patch fixes a race condition in page fault handling.</summary>
  </entry>
  <entry>
    <title>[RFC] mm: add new page allocator</title>
    <author><name>Bob Hacker</name></author>
    <link href="https://lore.kernel.org/linux-mm/msg002"/>
    <id>msg002@lore</id>
    <updated>2026-04-16T08:30:00Z</updated>
    <summary>Proposal for a new page allocation strategy.</summary>
  </entry>
</feed>"""


class TestParseFeed:
    def test_returns_correct_count(self):
        activities = parse_feed(SAMPLE_ATOM, "mm")
        assert len(activities) == 2

    def test_activity_fields(self):
        activities = parse_feed(SAMPLE_ATOM, "mm")
        act = activities[0]
        assert act.source == "lore"
        assert act.subsystem == "mm"
        assert "page fault" in act.title
        assert act.author == "Alice Dev"
        assert act.date == "2026-04-17T10:00:00Z"
        assert "msg001" in act.url
        assert act.unique_id == "msg001@lore"

    def test_empty_feed(self):
        empty = '<?xml version="1.0"?><feed xmlns="http://www.w3.org/2005/Atom"></feed>'
        assert parse_feed(empty, "mm") == []


class TestCleanTitle:
    def test_strips_whitespace(self):
        assert _clean_title("  hello  ") == "hello"

    def test_replaces_newlines(self):
        assert _clean_title("line1\nline2") == "line1 line2"


class TestExtractAuthor:
    def test_from_author_attr(self):
        class Entry:
            author = "Test Author"
        assert _extract_author(Entry()) == "Test Author"

    def test_unknown_fallback(self):
        class Entry:
            pass
        assert _extract_author(Entry()) == "unknown"


class TestExtractDate:
    def test_prefers_updated(self):
        class Entry:
            updated = "2026-01-01"
            published = "2025-12-31"
        assert _extract_date(Entry()) == "2026-01-01"

    def test_falls_back_to_published(self):
        class Entry:
            updated = None
            published = "2025-12-31"
        assert _extract_date(Entry()) == "2025-12-31"


class TestExtractSummary:
    def test_from_summary(self):
        class Entry:
            summary = "Short summary"
        assert _extract_summary(Entry()) == "Short summary"

    def test_truncates_long(self):
        class Entry:
            summary = "x" * 600
        assert len(_extract_summary(Entry())) == 500


class TestExtractMessageId:
    def test_uses_id(self):
        class Entry:
            id = "msg@123"
            link = "https://example.com"
        assert _extract_message_id(Entry()) == "msg@123"

    def test_falls_back_to_link(self):
        class Entry:
            id = ""
            link = "https://example.com"
        assert _extract_message_id(Entry()) == "https://example.com"

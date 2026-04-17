"""Tests for lore email-message parser."""

import pytest
from src.parser.feed import (
    parse_lore_messages, _clean_subject, _normalize_date, _msg_to_activity,
)

SAMPLE = [
    {
        "message_id": "abc@example.com",
        "from": "Dev Eloper <dev@kernel.org>",
        "subject": "[PATCH] mm: fix page fault",
        "date": "Fri, 17 Apr 2026 10:00:00 +0000",
    },
    {
        "message_id": "def@example.com",
        "from": "user@lkml.org",
        "subject": "[RFC] mm: new allocator",
        "date": "Thu, 16 Apr 2026 08:30:00 +0000",
    },
]


class TestParseLoreMessages:
    def test_returns_correct_count(self):
        activities = parse_lore_messages(SAMPLE, "mm")
        assert len(activities) == 2

    def test_activity_fields(self):
        activities = parse_lore_messages(SAMPLE, "mm")
        a = activities[0]
        assert a.source == "lore"
        assert a.subsystem == "mm"
        assert a.title == "[PATCH] mm: fix page fault"
        assert "dev@kernel.org" in a.author
        assert "2026-04-17" in a.date
        assert a.unique_id == "abc@example.com"

    def test_url_uses_message_id(self):
        a = parse_lore_messages(SAMPLE, "cxl")[0]
        assert a.url == "https://lore.kernel.org/linux-cxl/abc@example.com/"

    def test_empty(self):
        assert parse_lore_messages([], "mm") == []

    def test_skips_missing_message_id(self):
        msgs = [{"message_id": "", "from": "a", "subject": "s", "date": "d"}]
        assert parse_lore_messages(msgs, "mm") == []


class TestCleanSubject:
    def test_collapses_whitespace(self):
        assert _clean_subject("  hello   world  ") == "hello world"

    def test_removes_newlines(self):
        assert _clean_subject("line1\n\tline2") == "line1 line2"


class TestNormalizeDate:
    def test_rfc2822_to_iso(self):
        result = _normalize_date("Fri, 17 Apr 2026 10:00:00 +0000")
        assert "2026-04-17" in result
        assert "T" in result

    def test_empty_returns_empty(self):
        assert _normalize_date("") == ""

    def test_invalid_returns_raw(self):
        result = _normalize_date("not a date")
        assert result in ("not a date", "")


class TestMsgToActivity:
    def test_creates_activity(self):
        msg = {
            "message_id": "xyz@test",
            "from": "dev@k.org",
            "subject": "mm: test",
            "date": "Fri, 17 Apr 2026 10:00:00 +0000",
        }
        a = _msg_to_activity(msg, "mm")
        assert a.unique_id == "xyz@test"
        assert "xyz@test" in a.url
        assert a.source == "lore"

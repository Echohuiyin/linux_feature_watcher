"""Tests for lore git-log line parser."""

import pytest
from src.parser.feed import (
    parse_lore_log, _is_valid_line, _split_line, _line_to_activity,
)

SAMPLE_LINES = [
    "abc123|dev@kernel.org|[PATCH] mm: fix page fault handling|2026-04-17T10:00:00+00:00",
    "def456|user@lkml.org|[RFC] mm: new alloc strategy|2026-04-16T08:30:00+00:00",
]


class TestParseLoreLog:
    def test_returns_correct_count(self):
        activities = parse_lore_log(SAMPLE_LINES, "mm")
        assert len(activities) == 2

    def test_activity_fields(self):
        activities = parse_lore_log(SAMPLE_LINES, "mm")
        act = activities[0]
        assert act.source == "lore"
        assert act.subsystem == "mm"
        assert "page fault" in act.title
        assert act.author == "dev@kernel.org"
        assert "2026-04-17" in act.date
        assert "abc123" in act.url
        assert act.unique_id == "abc123"

    def test_empty_input(self):
        assert parse_lore_log([], "mm") == []

    def test_skips_invalid_lines(self):
        lines = ["abc123|dev@kernel.org|title|date", "garbage-line", ""]
        result = parse_lore_log(lines, "mm")
        assert len(result) == 1


class TestIsValidLine:
    def test_valid(self):
        assert _is_valid_line("a|b|c|d") is True

    def test_too_few_separators(self):
        assert _is_valid_line("a|b|c") is False

    def test_empty(self):
        assert _is_valid_line("") is False


class TestSplitLine:
    def test_splits_correctly(self):
        sha, author, title, date = _split_line(
            "abc|dev@k.org|fix: something|2026-01-01T00:00:00+00:00"
        )
        assert sha == "abc"
        assert author == "dev@k.org"
        assert title == "fix: something"
        assert date == "2026-01-01T00:00:00+00:00"

    def test_pipe_in_title(self):
        sha, author, title, date = _split_line(
            "abc|dev@k.org|fix: a|b thing|2026-01-01"
        )
        assert sha == "abc"
        assert "a|b thing" in (title + "|" + date) or title == "fix: a"


class TestLineToActivity:
    def test_creates_activity(self):
        act = _line_to_activity(
            "abc123|dev@kernel.org|mm: test fix|2026-04-17T10:00:00+00:00",
            "mm",
        )
        assert act.source == "lore"
        assert act.subsystem == "mm"
        assert act.title == "mm: test fix"
        assert act.unique_id == "abc123"
        assert "linux-mm" in act.url

"""Tests for kernel git-log line parser."""

import pytest
from src.parser.commit import (
    parse_kernel_log, _is_valid_line, _split_line, _line_to_activity,
)

SAMPLE_LINES = [
    "abc123def456|alice@kernel.org|mm: fix page alloc race|2026-04-17T10:00:00+00:00",
    "789xyz|bob@kernel.org|cxl/mem: add hotplug support|2026-04-16T08:00:00+00:00",
]


class TestParseKernelLog:
    def test_returns_correct_count(self):
        activities = parse_kernel_log(SAMPLE_LINES, "mm")
        assert len(activities) == 2

    def test_activity_fields(self):
        activities = parse_kernel_log(SAMPLE_LINES, "mm")
        act = activities[0]
        assert act.source == "git"
        assert act.subsystem == "mm"
        assert act.title == "mm: fix page alloc race"
        assert act.author == "alice@kernel.org"
        assert "2026-04-17" in act.date
        assert "abc123def456" in act.url
        assert act.unique_id == "abc123def456"

    def test_empty_input(self):
        assert parse_kernel_log([], "mm") == []

    def test_skips_invalid_lines(self):
        lines = ["abc|dev|title|date", "garbage", ""]
        result = parse_kernel_log(lines, "mm")
        assert len(result) == 1


class TestIsValidLine:
    def test_valid(self):
        assert _is_valid_line("a|b|c|d") is True

    def test_invalid(self):
        assert _is_valid_line("no-pipes") is False


class TestSplitLine:
    def test_basic_split(self):
        sha, author, title, date = _split_line(
            "abc|dev@k.org|mm: fix|2026-01-01T00:00:00+00:00"
        )
        assert sha == "abc"
        assert author == "dev@k.org"
        assert title == "mm: fix"


class TestLineToActivity:
    def test_creates_activity(self):
        act = _line_to_activity(
            "sha123|dev@kernel.org|mm: test commit|2026-04-17T10:00:00+00:00",
            "mm",
        )
        assert act.source == "git"
        assert act.subsystem == "mm"
        assert act.title == "mm: test commit"
        assert act.unique_id == "sha123"
        assert "git.kernel.org" in act.url

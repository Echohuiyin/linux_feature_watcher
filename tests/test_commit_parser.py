"""Tests for GitHub commit parser."""

import pytest
from src.parser.commit import (
    parse_commits, _extract_title, _extract_author,
    _extract_date, _extract_summary,
)

SAMPLE_COMMITS = [
    {
        "sha": "abc123def456",
        "commit": {
            "message": "mm: fix page alloc race condition\n\n"
                       "This fixes a race between page allocation and reclaim\n"
                       "that could lead to use-after-free.",
            "author": {"name": "Alice Dev", "date": "2026-04-17T10:00:00Z"},
        },
        "html_url": "https://github.com/torvalds/linux/commit/abc123def456",
    },
    {
        "sha": "789xyz",
        "commit": {
            "message": "cxl/mem: add hotplug support",
            "author": {"name": "Bob CXL", "date": "2026-04-16T08:00:00Z"},
        },
        "html_url": "https://github.com/torvalds/linux/commit/789xyz",
    },
]


class TestParseCommits:
    def test_returns_correct_count(self):
        activities = parse_commits(SAMPLE_COMMITS, "mm")
        assert len(activities) == 2

    def test_activity_fields(self):
        activities = parse_commits(SAMPLE_COMMITS, "mm")
        act = activities[0]
        assert act.source == "git"
        assert act.subsystem == "mm"
        assert act.title == "mm: fix page alloc race condition"
        assert act.author == "Alice Dev"
        assert act.date == "2026-04-17T10:00:00Z"
        assert "abc123" in act.url
        assert act.unique_id == "abc123def456"

    def test_empty_list(self):
        assert parse_commits([], "mm") == []


class TestExtractTitle:
    def test_first_line(self):
        info = {"message": "title line\n\nbody text"}
        assert _extract_title(info) == "title line"

    def test_single_line(self):
        info = {"message": "just a title"}
        assert _extract_title(info) == "just a title"

    def test_empty_message(self):
        assert _extract_title({}) == ""


class TestExtractAuthor:
    def test_extracts_name(self):
        info = {"author": {"name": "Dev"}}
        assert _extract_author(info) == "Dev"

    def test_missing_author(self):
        assert _extract_author({}) == "unknown"


class TestExtractDate:
    def test_extracts_date(self):
        info = {"author": {"date": "2026-01-01"}}
        assert _extract_date(info) == "2026-01-01"

    def test_missing_date(self):
        assert _extract_date({}) == ""


class TestExtractSummary:
    def test_body_after_title(self):
        info = {"message": "title\n\nbody content here"}
        assert _extract_summary(info) == "body content here"

    def test_no_body(self):
        info = {"message": "title only"}
        assert _extract_summary(info) == ""

    def test_truncates(self):
        info = {"message": "title\n" + "x" * 600}
        assert len(_extract_summary(info)) == 500

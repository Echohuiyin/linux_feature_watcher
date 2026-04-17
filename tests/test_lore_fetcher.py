"""Tests for lore.kernel.org git-based fetcher."""

import os
import pytest
from unittest.mock import patch
from src.fetcher.lore import (
    fetch_lore_messages, fetch_all_lore_messages,
    _find_latest_shard, parse_email_headers, clean_message_id,
    LORE_REPOS,
)

SAMPLE_EMAIL = (
    "Received: from example.com (example.com [1.2.3.4])\n"
    "\tby smtp.kernel.org\n"
    "Date: Fri, 17 Apr 2026 10:00:00 +0000\n"
    "From: Dev Eloper <dev@kernel.org>\n"
    "Subject: [PATCH] mm: fix\n"
    "Message-ID: <test-msg-001@example.com>\n"
    "\n"
    "Body text here\n"
)


class TestParseEmailHeaders:
    def test_extracts_standard_headers(self):
        h = parse_email_headers(SAMPLE_EMAIL)
        assert h["from"] == "Dev Eloper <dev@kernel.org>"
        assert h["subject"] == "[PATCH] mm: fix"
        assert h["message-id"] == "<test-msg-001@example.com>"

    def test_stops_at_blank_line(self):
        h = parse_email_headers("Subject: test\n\nBody: should not parse")
        assert "body" not in h

    def test_ignores_continuation_lines(self):
        text = "Subject: first\n\tcontinuation\nFrom: dev@k.org\n\n"
        h = parse_email_headers(text)
        assert h["subject"] == "first"
        assert h["from"] == "dev@k.org"


class TestCleanMessageId:
    def test_strips_brackets(self):
        assert clean_message_id("<abc@x.y>") == "abc@x.y"

    def test_no_brackets(self):
        assert clean_message_id("abc@x.y") == "abc@x.y"

    def test_trims_whitespace(self):
        assert clean_message_id("  <abc@x.y>  ") == "abc@x.y"


class TestFindLatestShard:
    @pytest.mark.asyncio(loop_scope="function")
    async def test_finds_highest(self):
        async def mock_run_git(cmd, cwd=None):
            url = cmd[-1]
            if "/0" in url or "/1" in url:
                return "sha refs/heads/master"
            raise RuntimeError("not found")

        with patch("src.fetcher.lore._run_git", side_effect=mock_run_git):
            shard = await _find_latest_shard(LORE_REPOS["mm"])
        assert shard == 1

    @pytest.mark.asyncio(loop_scope="function")
    async def test_raises_when_none(self):
        async def mock_run_git(cmd, cwd=None):
            raise RuntimeError("not found")

        with patch("src.fetcher.lore._run_git", side_effect=mock_run_git):
            with pytest.raises(RuntimeError, match="No reachable"):
                await _find_latest_shard(LORE_REPOS["mm"])


class TestFetchLoreMessages:
    @pytest.mark.asyncio(loop_scope="function")
    async def test_returns_parsed_messages(self, tmp_path):
        async def mock_run_git(cmd, cwd=None, timeout=None):
            if "ls-remote" in cmd:
                if "/0" in cmd[-1]:
                    return "sha refs/heads/master"
                raise RuntimeError("not found")
            if "clone" in cmd:
                os.makedirs(cmd[-1], exist_ok=True)
                return ""
            if cmd[:2] == ["git", "log"]:
                return "aaa111\nbbb222\n"
            if cmd[:2] == ["git", "show"]:
                return SAMPLE_EMAIL
            return ""

        with patch("src.fetcher.lore._run_git", side_effect=mock_run_git):
            msgs = await fetch_lore_messages("mm", str(tmp_path / "cache"))
        assert len(msgs) == 2
        assert msgs[0]["message_id"] == "test-msg-001@example.com"
        assert "dev@kernel.org" in msgs[0]["from"]
        assert msgs[0]["subject"] == "[PATCH] mm: fix"

    @pytest.mark.asyncio(loop_scope="function")
    async def test_skips_messages_without_id(self, tmp_path):
        email_no_id = "Subject: test\nFrom: dev@k.org\n\nbody"

        async def mock_run_git(cmd, cwd=None, timeout=None):
            if "ls-remote" in cmd:
                if "/0" in cmd[-1]:
                    return "sha refs/heads/master"
                raise RuntimeError("not found")
            if "clone" in cmd:
                os.makedirs(cmd[-1], exist_ok=True)
                return ""
            if cmd[:2] == ["git", "log"]:
                return "aaa\n"
            if cmd[:2] == ["git", "show"]:
                return email_no_id
            return ""

        with patch("src.fetcher.lore._run_git", side_effect=mock_run_git):
            msgs = await fetch_lore_messages("mm", str(tmp_path / "cache"))
        assert msgs == []

    @pytest.mark.asyncio(loop_scope="function")
    async def test_unknown_subsystem_raises(self):
        with pytest.raises(ValueError, match="Unknown subsystem"):
            await fetch_lore_messages("unknown")


class TestFetchAllLoreMessages:
    @pytest.mark.asyncio(loop_scope="function")
    async def test_fetches_all(self, tmp_path):
        async def mock_run_git(cmd, cwd=None, timeout=None):
            if "ls-remote" in cmd:
                if "/0" in cmd[-1]:
                    return "sha refs/heads/master"
                raise RuntimeError("not found")
            if "clone" in cmd:
                os.makedirs(cmd[-1], exist_ok=True)
                return ""
            if cmd[:2] == ["git", "log"]:
                return "aaa\n"
            if cmd[:2] == ["git", "show"]:
                return SAMPLE_EMAIL
            return ""

        with patch("src.fetcher.lore._run_git", side_effect=mock_run_git):
            results = await fetch_all_lore_messages(str(tmp_path / "cache"))
        assert "mm" in results
        assert "cxl" in results
        assert len(results["mm"]) == 1

    @pytest.mark.asyncio(loop_scope="function")
    async def test_continues_on_failure(self, tmp_path):
        async def mock_run_git(cmd, cwd=None, timeout=None):
            if "ls-remote" in cmd:
                if "linux-mm" in cmd[-1]:
                    raise RuntimeError("network")
                if "/0" in cmd[-1]:
                    return "sha refs/heads/master"
                raise RuntimeError("not found")
            if "clone" in cmd:
                os.makedirs(cmd[-1], exist_ok=True)
                return ""
            if cmd[:2] == ["git", "log"]:
                return "aaa\n"
            if cmd[:2] == ["git", "show"]:
                return SAMPLE_EMAIL
            return ""

        with patch("src.fetcher.lore._run_git", side_effect=mock_run_git):
            results = await fetch_all_lore_messages(str(tmp_path / "cache"))
        assert results["mm"] == []
        assert len(results["cxl"]) == 1

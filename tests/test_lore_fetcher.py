"""Tests for lore.kernel.org git-based fetcher."""

import pytest
from unittest.mock import AsyncMock, patch, MagicMock
from src.fetcher.lore import (
    fetch_lore_log, fetch_all_lore_logs,
    _find_latest_shard, LORE_REPOS,
)

SAMPLE_LOG = (
    "abc123|dev@kernel.org|[PATCH] mm: fix fault|2026-04-17T10:00:00+00:00\n"
    "def456|user@lkml.org|[RFC] mm: new alloc|2026-04-16T08:00:00+00:00\n"
)


class TestFindLatestShard:
    @pytest.mark.asyncio(loop_scope="function")
    async def test_finds_highest_shard(self):
        call_count = 0

        async def mock_run_git(cmd, cwd=None):
            nonlocal call_count
            call_count += 1
            url = cmd[-1]
            if "/0" in url or "/1" in url:
                return "sha refs/heads/master"
            raise RuntimeError("not found")

        with patch("src.fetcher.lore._run_git", side_effect=mock_run_git):
            shard = await _find_latest_shard(LORE_REPOS["mm"])
        assert shard == 1

    @pytest.mark.asyncio(loop_scope="function")
    async def test_returns_zero_when_only_shard_zero(self):
        async def mock_run_git(cmd, cwd=None):
            if "/0" in cmd[-1]:
                return "sha refs/heads/master"
            raise RuntimeError("not found")

        with patch("src.fetcher.lore._run_git", side_effect=mock_run_git):
            shard = await _find_latest_shard(LORE_REPOS["mm"])
        assert shard == 0


class TestFetchLoreLog:
    @pytest.mark.asyncio(loop_scope="function")
    async def test_returns_log_lines(self, tmp_path):
        async def mock_run_git(cmd, cwd=None):
            if "ls-remote" in cmd:
                if "/0" in cmd[-1]:
                    return "sha refs/heads/master"
                raise RuntimeError("not found")
            if "clone" in cmd:
                import os
                os.makedirs(cmd[-1], exist_ok=True)
                return ""
            if "log" in cmd:
                return SAMPLE_LOG
            return ""

        with patch("src.fetcher.lore._run_git", side_effect=mock_run_git):
            lines = await fetch_lore_log("mm", str(tmp_path / "cache"))
        assert len(lines) == 2
        assert "abc123" in lines[0]

    @pytest.mark.asyncio(loop_scope="function")
    async def test_unknown_subsystem_raises(self):
        with pytest.raises(ValueError, match="Unknown subsystem"):
            await fetch_lore_log("unknown")


class TestFetchAllLoreLogs:
    @pytest.mark.asyncio(loop_scope="function")
    async def test_fetches_all_subsystems(self, tmp_path):
        async def mock_run_git(cmd, cwd=None):
            if "ls-remote" in cmd:
                if "/0" in cmd[-1]:
                    return "sha refs/heads/master"
                raise RuntimeError("not found")
            if "clone" in cmd:
                import os
                os.makedirs(cmd[-1], exist_ok=True)
                return ""
            if "log" in cmd:
                return SAMPLE_LOG
            return ""

        with patch("src.fetcher.lore._run_git", side_effect=mock_run_git):
            results = await fetch_all_lore_logs(str(tmp_path / "cache"))
        assert "mm" in results
        assert "cxl" in results
        assert len(results["mm"]) == 2

    @pytest.mark.asyncio(loop_scope="function")
    async def test_continues_on_failure(self, tmp_path):
        call_idx = {"n": 0}

        async def mock_run_git(cmd, cwd=None):
            call_idx["n"] += 1
            if "ls-remote" in cmd:
                if "linux-mm" in cmd[-1] and "/0" in cmd[-1]:
                    raise RuntimeError("network error")
                if "/0" in cmd[-1]:
                    return "sha refs/heads/master"
                raise RuntimeError("not found")
            if "clone" in cmd:
                import os
                os.makedirs(cmd[-1], exist_ok=True)
                return ""
            if "log" in cmd:
                return SAMPLE_LOG
            return ""

        with patch("src.fetcher.lore._run_git", side_effect=mock_run_git):
            results = await fetch_all_lore_logs(str(tmp_path / "cache"))
        assert results["mm"] == []
        assert len(results["cxl"]) == 2

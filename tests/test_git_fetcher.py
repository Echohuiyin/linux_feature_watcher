"""Tests for kernel git repo fetcher."""

import os
import pytest
from unittest.mock import patch
from src.fetcher.git import (
    fetch_kernel_log, fetch_all_kernel_logs, SUBSYSTEM_PATHS, KERNEL_MIRRORS,
)

SAMPLE_LOG = (
    "aaa111|dev@kernel.org|mm: fix page alloc|2026-04-17T10:00:00+00:00\n"
    "bbb222|dev@kernel.org|mm: update reclaim|2026-04-16T08:00:00+00:00\n"
)


class TestFetchKernelLog:
    @pytest.mark.asyncio(loop_scope="function")
    async def test_returns_log_lines(self, tmp_path):
        async def mock_run_git(cmd, cwd=None):
            if "clone" in cmd:
                os.makedirs(cmd[-1], exist_ok=True)
                return ""
            if "log" in cmd:
                return SAMPLE_LOG
            return ""

        with patch("src.fetcher.git._run_git", side_effect=mock_run_git):
            lines = await fetch_kernel_log("mm", str(tmp_path / "cache"))
        assert len(lines) == 2
        assert "aaa111" in lines[0]

    @pytest.mark.asyncio(loop_scope="function")
    async def test_unknown_subsystem_raises(self):
        with pytest.raises(ValueError, match="Unknown subsystem"):
            await fetch_kernel_log("unknown")


class TestFetchAllKernelLogs:
    @pytest.mark.asyncio(loop_scope="function")
    async def test_fetches_all_subsystems(self, tmp_path):
        async def mock_run_git(cmd, cwd=None):
            if "clone" in cmd:
                os.makedirs(cmd[-1], exist_ok=True)
                return ""
            if "log" in cmd:
                return SAMPLE_LOG
            return ""

        with patch("src.fetcher.git._run_git", side_effect=mock_run_git):
            results = await fetch_all_kernel_logs(str(tmp_path / "cache"))
        assert "mm" in results
        assert "cxl" in results
        assert len(results["mm"]) == 2

    @pytest.mark.asyncio(loop_scope="function")
    async def test_continues_on_failure(self, tmp_path):
        async def mock_run_git(cmd, cwd=None):
            if "clone" in cmd:
                os.makedirs(cmd[-1], exist_ok=True)
                return ""
            if "log" in cmd:
                if "mm/" in cmd:
                    raise RuntimeError("git error")
                return SAMPLE_LOG
            return ""

        with patch("src.fetcher.git._run_git", side_effect=mock_run_git):
            results = await fetch_all_kernel_logs(str(tmp_path / "cache"))
        assert results["mm"] == []
        assert len(results["cxl"]) == 2


def test_kernel_mirrors_fallback_chain():
    assert len(KERNEL_MIRRORS) >= 4
    assert any(m.startswith("git://") for m in KERNEL_MIRRORS)
    assert any("github.com" in m for m in KERNEL_MIRRORS)

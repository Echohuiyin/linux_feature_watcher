"""Tests for GitHub mirror commit fetcher."""

import pytest
import httpx
from pytest_httpx import HTTPXMock
from src.fetcher.git import (
    build_commits_url, fetch_commits, fetch_all_commits,
    GITHUB_API, SUBSYSTEM_PATHS,
)

SAMPLE_COMMITS = [
    {
        "sha": "abc123",
        "commit": {
            "message": "mm: fix page alloc",
            "author": {"name": "Dev", "date": "2026-04-17T10:00:00Z"},
        },
        "html_url": "https://github.com/torvalds/linux/commit/abc123",
    }
]


class TestBuildCommitsUrl:
    def test_mm_path(self):
        url = build_commits_url("mm")
        assert "path=mm/" in url

    def test_cxl_path(self):
        url = build_commits_url("cxl")
        assert "path=drivers/cxl/" in url

    def test_per_page(self):
        url = build_commits_url("mm", per_page=10)
        assert "per_page=10" in url

    def test_unknown_raises(self):
        with pytest.raises(ValueError, match="Unknown subsystem"):
            build_commits_url("unknown")


@pytest.mark.asyncio(loop_scope="function")
class TestFetchCommits:
    async def test_returns_commits(self, httpx_mock: HTTPXMock):
        url = build_commits_url("mm")
        httpx_mock.add_response(url=url, json=SAMPLE_COMMITS)
        async with httpx.AsyncClient() as client:
            result = await fetch_commits(client, "mm")
        assert len(result) == 1
        assert result[0]["sha"] == "abc123"

    async def test_raises_on_http_error(self, httpx_mock: HTTPXMock):
        url = build_commits_url("mm")
        httpx_mock.add_response(url=url, status_code=403)
        async with httpx.AsyncClient() as client:
            with pytest.raises(httpx.HTTPStatusError):
                await fetch_commits(client, "mm")


@pytest.mark.asyncio(loop_scope="function")
class TestFetchAllCommits:
    async def test_fetches_all_subsystems(self, httpx_mock: HTTPXMock):
        for sub in SUBSYSTEM_PATHS:
            url = build_commits_url(sub)
            httpx_mock.add_response(url=url, json=SAMPLE_COMMITS)
        async with httpx.AsyncClient() as client:
            results = await fetch_all_commits(client)
        assert "mm" in results
        assert "cxl" in results
        assert len(results["mm"]) == 1

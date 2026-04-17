"""Tests for lore.kernel.org Atom feed fetcher."""

import pytest
import httpx
from pytest_httpx import HTTPXMock
from src.fetcher.lore import build_feed_url, fetch_feed, fetch_all_feeds, FEED_URLS

SAMPLE_ATOM = """<?xml version="1.0"?>
<feed xmlns="http://www.w3.org/2005/Atom">
  <title>linux-mm</title>
  <entry><title>test patch</title></entry>
</feed>"""


class TestBuildFeedUrl:
    def test_mm_url(self):
        url = build_feed_url("mm")
        assert "linux-mm" in url

    def test_cxl_url(self):
        url = build_feed_url("cxl")
        assert "linux-cxl" in url

    def test_unknown_raises(self):
        with pytest.raises(ValueError, match="Unknown subsystem"):
            build_feed_url("unknown")


@pytest.mark.asyncio(loop_scope="function")
class TestFetchFeed:
    async def test_returns_xml(self, httpx_mock: HTTPXMock):
        httpx_mock.add_response(url=FEED_URLS["mm"], text=SAMPLE_ATOM)
        async with httpx.AsyncClient() as client:
            result = await fetch_feed(client, "mm")
        assert "<feed" in result
        assert "test patch" in result

    async def test_raises_on_http_error(self, httpx_mock: HTTPXMock):
        httpx_mock.add_response(url=FEED_URLS["mm"], status_code=500)
        async with httpx.AsyncClient() as client:
            with pytest.raises(httpx.HTTPStatusError):
                await fetch_feed(client, "mm")


@pytest.mark.asyncio(loop_scope="function")
class TestFetchAllFeeds:
    async def test_fetches_all_subsystems(self, httpx_mock: HTTPXMock):
        for url in FEED_URLS.values():
            httpx_mock.add_response(url=url, text=SAMPLE_ATOM)
        async with httpx.AsyncClient() as client:
            results = await fetch_all_feeds(client)
        assert "mm" in results
        assert "cxl" in results
        assert "<feed" in results["mm"]

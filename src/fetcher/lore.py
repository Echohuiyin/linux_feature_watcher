"""Fetch Atom feeds from lore.kernel.org mailing lists."""

import httpx

FEED_URLS = {
    "mm": "https://lore.kernel.org/linux-mm/?q=*&x=A",
    "cxl": "https://lore.kernel.org/linux-cxl/?q=*&x=A",
}

DEFAULT_TIMEOUT = 30.0


def build_feed_url(subsystem: str) -> str:
    if subsystem not in FEED_URLS:
        raise ValueError(f"Unknown subsystem: {subsystem}")
    return FEED_URLS[subsystem]


async def fetch_feed(
    client: httpx.AsyncClient,
    subsystem: str,
    timeout: float = DEFAULT_TIMEOUT,
) -> str:
    """Fetch the Atom feed XML for a given subsystem."""
    url = build_feed_url(subsystem)
    response = await client.get(url, timeout=timeout)
    response.raise_for_status()
    return response.text


async def fetch_all_feeds(
    client: httpx.AsyncClient,
    timeout: float = DEFAULT_TIMEOUT,
) -> dict[str, str]:
    """Fetch Atom feeds for all tracked subsystems. Returns {subsystem: xml}."""
    results = {}
    for subsystem in FEED_URLS:
        results[subsystem] = await fetch_feed(client, subsystem, timeout)
    return results

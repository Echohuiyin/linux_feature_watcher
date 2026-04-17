"""Fetch commit data from GitHub mirror of the Linux kernel."""

import httpx

GITHUB_API = "https://api.github.com/repos/torvalds/linux/commits"

SUBSYSTEM_PATHS = {
    "mm": "mm/",
    "cxl": "drivers/cxl/",
}

DEFAULT_TIMEOUT = 30.0
DEFAULT_PER_PAGE = 30


def build_commits_url(
    subsystem: str,
    per_page: int = DEFAULT_PER_PAGE,
) -> str:
    if subsystem not in SUBSYSTEM_PATHS:
        raise ValueError(f"Unknown subsystem: {subsystem}")
    path = SUBSYSTEM_PATHS[subsystem]
    return f"{GITHUB_API}?path={path}&per_page={per_page}"


async def fetch_commits(
    client: httpx.AsyncClient,
    subsystem: str,
    per_page: int = DEFAULT_PER_PAGE,
    timeout: float = DEFAULT_TIMEOUT,
) -> list[dict]:
    """Fetch recent commits for a subsystem from GitHub API."""
    url = build_commits_url(subsystem, per_page)
    response = await client.get(url, timeout=timeout)
    response.raise_for_status()
    return response.json()


async def fetch_all_commits(
    client: httpx.AsyncClient,
    per_page: int = DEFAULT_PER_PAGE,
    timeout: float = DEFAULT_TIMEOUT,
) -> dict[str, list[dict]]:
    """Fetch commits for all tracked subsystems. Returns {subsystem: [commits]}."""
    results = {}
    for subsystem in SUBSYSTEM_PATHS:
        results[subsystem] = await fetch_commits(
            client, subsystem, per_page, timeout
        )
    return results

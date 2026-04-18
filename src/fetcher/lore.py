"""Fetch mailing list entries from lore.kernel.org via git protocol.

lore.kernel.org uses Anubis bot protection on its web interface, so we
use the underlying public-inbox git repos instead. Each list is sharded
into repos numbered 0, 1, 2, ... with the highest shard holding the
most recent messages.

In public-inbox format, each commit's tree contains a single `m` blob
with the full raw email. We extract Message-ID, From, Subject, and Date
from the email headers to build proper lore.kernel.org URLs.
"""

import asyncio
import os
import shutil
import logging

logger = logging.getLogger(__name__)

LORE_REPOS = {
    "mm": "https://lore.kernel.org/linux-mm/{shard}",
    "cxl": "https://lore.kernel.org/linux-cxl/{shard}",
}

DEFAULT_DEPTH = 50
MAX_RETRIES = 3
RETRY_DELAY = 2
GIT_TIMEOUT = 60
HEADER_READ_BYTES = 4096


async def _run_git(
    cmd: list[str], cwd: str | None = None, timeout: int = GIT_TIMEOUT,
) -> str:
    proc = await asyncio.create_subprocess_exec(
        *cmd, stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE, cwd=cwd,
    )
    try:
        stdout, stderr = await asyncio.wait_for(
            proc.communicate(), timeout=timeout,
        )
    except asyncio.TimeoutError:
        proc.kill()
        await proc.wait()
        raise RuntimeError(f"git timed out after {timeout}s: {' '.join(cmd)}")
    if proc.returncode != 0:
        raise RuntimeError(f"git failed: {stderr.decode().strip()}")
    return stdout.decode(errors="replace")


async def _find_latest_shard(base_url: str) -> int:
    latest = -1
    for shard in range(10):
        url = base_url.format(shard=shard)
        try:
            await _run_git(["git", "ls-remote", "--heads", url])
            latest = shard
        except RuntimeError:
            break
    if latest < 0:
        raise RuntimeError(f"No reachable shard for {base_url}")
    return latest


async def _clone_or_fetch(repo_url: str, local_path: str, depth: int):
    for attempt in range(MAX_RETRIES):
        try:
            if os.path.exists(local_path):
                await _run_git(
                    ["git", "fetch", "--depth", str(depth)],
                    cwd=local_path,
                )
            else:
                os.makedirs(os.path.dirname(local_path), exist_ok=True)
                await _run_git([
                    "git", "clone", "--bare", "--depth", str(depth),
                    repo_url, local_path,
                ])
            return
        except RuntimeError:
            if os.path.exists(local_path) and attempt == 0:
                shutil.rmtree(local_path, ignore_errors=True)
            if attempt < MAX_RETRIES - 1:
                await asyncio.sleep(RETRY_DELAY * (attempt + 1))
    raise RuntimeError(f"Failed after {MAX_RETRIES} retries: {repo_url}")


async def _try_shards_descending(base_url: str, top_shard: int,
                                  cache_dir: str, subsystem: str,
                                  depth: int) -> str:
    for shard in range(top_shard, -1, -1):
        repo_url = base_url.format(shard=shard)
        local_path = os.path.join(cache_dir, f"{subsystem}_{shard}.git")
        try:
            await _clone_or_fetch(repo_url, local_path, depth)
            return local_path
        except RuntimeError:
            logger.warning("Shard %d failed for %s, trying lower",
                           shard, subsystem)
    raise RuntimeError(f"All shards failed for {subsystem}")


def parse_email_headers(text: str) -> dict:
    """Parse email headers into a dict of {lowercase_key: value}."""
    headers = {}
    for raw_line in text.split("\n"):
        if raw_line == "":
            break
        if raw_line[0:1].isspace():
            continue
        key, sep, val = raw_line.partition(":")
        if not sep:
            continue
        k = key.strip().lower()
        if k and k not in headers:
            headers[k] = val.strip()
    return headers


def clean_message_id(mid: str) -> str:
    """Strip angle brackets from a Message-ID header value."""
    mid = mid.strip()
    if mid.startswith("<") and mid.endswith(">"):
        mid = mid[1:-1]
    return mid


async def _get_recent_shas(local_path: str, depth: int) -> list[str]:
    output = await _run_git(
        ["git", "log", "--format=%H", f"-{depth}"], cwd=local_path,
    )
    return [s for s in output.strip().splitlines() if s]


async def _read_headers(local_path: str, sha: str) -> dict:
    """Read the first HEADER_READ_BYTES of the 'm' blob and parse headers."""
    text = await _run_git(
        ["git", "show", f"{sha}:m"], cwd=local_path,
    )
    return parse_email_headers(text[:HEADER_READ_BYTES])


async def fetch_lore_messages(
    subsystem: str,
    cache_dir: str = ".cache/lore",
    depth: int = DEFAULT_DEPTH,
) -> list[dict]:
    """Fetch recent lore messages as dicts with message-id, from, subject, date."""
    if subsystem not in LORE_REPOS:
        raise ValueError(f"Unknown subsystem: {subsystem}")

    base_url = LORE_REPOS[subsystem]
    top_shard = await _find_latest_shard(base_url)
    local_path = await _try_shards_descending(
        base_url, top_shard, cache_dir, subsystem, depth
    )

    shas = await _get_recent_shas(local_path, depth)
    results = []
    for sha in shas:
        try:
            headers = await _read_headers(local_path, sha)
            mid = clean_message_id(headers.get("message-id", ""))
            if not mid:
                continue
            results.append({
                "message_id": mid,
                "from": headers.get("from", ""),
                "subject": headers.get("subject", ""),
                "date": headers.get("date", ""),
                "in_reply_to": clean_message_id(headers.get("in-reply-to", "")),
                "references": headers.get("references", ""),
            })
        except Exception:
            logger.debug("Failed to read %s", sha, exc_info=True)
    return results


async def fetch_all_lore_messages(
    cache_dir: str = ".cache/lore",
    depth: int = DEFAULT_DEPTH,
) -> dict[str, list[dict]]:
    """Fetch messages for all tracked subsystems."""
    results = {}
    for subsystem in LORE_REPOS:
        try:
            results[subsystem] = await fetch_lore_messages(
                subsystem, cache_dir, depth
            )
        except Exception:
            logger.exception("Failed to fetch lore/%s", subsystem)
            results[subsystem] = []
    return results

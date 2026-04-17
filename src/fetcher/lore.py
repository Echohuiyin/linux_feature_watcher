"""Fetch mailing list entries from lore.kernel.org via git protocol.

lore.kernel.org uses Anubis bot protection on its web interface, so we
use the underlying public-inbox git repos instead. Each list is sharded
into repos numbered 0, 1, 2, ... with the highest shard holding the
most recent messages.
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

GIT_LOG_FMT = "%H|%ae|%s|%aI"
DEFAULT_DEPTH = 50
MAX_RETRIES = 3
RETRY_DELAY = 2
GIT_TIMEOUT = 60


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
    return stdout.decode()


async def _find_latest_shard(base_url: str) -> int:
    """Probe shards 0..9 to find the highest available one."""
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
    """Try cloning from the highest shard downward until one succeeds."""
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


async def fetch_lore_log(
    subsystem: str,
    cache_dir: str = ".cache/lore",
    depth: int = DEFAULT_DEPTH,
) -> list[str]:
    """Fetch recent mailing list entries as git-log lines."""
    if subsystem not in LORE_REPOS:
        raise ValueError(f"Unknown subsystem: {subsystem}")

    base_url = LORE_REPOS[subsystem]
    top_shard = await _find_latest_shard(base_url)
    local_path = await _try_shards_descending(
        base_url, top_shard, cache_dir, subsystem, depth
    )

    output = await _run_git([
        "git", "log", f"--format={GIT_LOG_FMT}", f"-{depth}",
    ], cwd=local_path)

    return [line for line in output.strip().splitlines() if line]


async def fetch_all_lore_logs(
    cache_dir: str = ".cache/lore",
    depth: int = DEFAULT_DEPTH,
) -> dict[str, list[str]]:
    """Fetch logs for all tracked subsystems. Returns {subsystem: [lines]}."""
    results = {}
    for subsystem in LORE_REPOS:
        try:
            results[subsystem] = await fetch_lore_log(
                subsystem, cache_dir, depth
            )
        except Exception:
            logger.exception("Failed to fetch lore/%s", subsystem)
            results[subsystem] = []
    return results

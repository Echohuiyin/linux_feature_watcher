"""Fetch kernel commit data via git protocol with multiple mirror fallback.

Tries git.kernel.org first, falls back to GitHub mirror. Uses shallow
clone + git log with path filters.
"""

import asyncio
import os
import logging

from src.config import KERNEL_GIT_MIRRORS as _CONFIG_KERNEL_MIRRORS

logger = logging.getLogger(__name__)

_DEFAULT_KERNEL_MIRRORS = [
    "https://git.kernel.org/pub/scm/linux/kernel/git/torvalds/linux.git",
    "https://github.com/torvalds/linux.git",
    "git://git.kernel.org/pub/scm/linux/kernel/git/torvalds/linux.git",
    "https://mirrors.edge.kernel.org/pub/scm/linux/kernel/git/torvalds/linux.git",
]
KERNEL_MIRRORS = _CONFIG_KERNEL_MIRRORS if _CONFIG_KERNEL_MIRRORS else _DEFAULT_KERNEL_MIRRORS

SUBSYSTEM_PATHS = {
    "mm": "mm/",
    "cxl": "drivers/cxl/",
}

GIT_LOG_FMT = "%H|%ae|%s|%aI"
DEFAULT_DEPTH = 200
MAX_RETRIES = 2
GIT_TIMEOUT = 120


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


async def _clone_or_fetch(local_path: str, depth: int):
    """Clone or fetch, trying each mirror with retries.

    If a local bare repo already exists but every fetch fails (network, shallow
    quirks), we keep using the existing clone so ``git log`` still returns data.
    Previously this raised and skipped all kernel/git activities.
    """
    if os.path.exists(local_path):
        last_err: str | None = None
        for attempt in range(MAX_RETRIES):
            try:
                await _run_git(
                    ["git", "fetch", "--depth", str(depth), "origin"],
                    cwd=local_path,
                )
                return
            except RuntimeError as e:
                last_err = str(e)
                if attempt < MAX_RETRIES - 1:
                    await asyncio.sleep(2)
        try:
            await _run_git(["git", "fetch", "origin"], cwd=local_path)
            return
        except RuntimeError as e:
            last_err = str(e)
        logger.warning(
            "git fetch failed for %s; using existing clone (may be stale): %s",
            local_path,
            last_err or "unknown",
        )
        return

    os.makedirs(os.path.dirname(local_path), exist_ok=True)
    last_err = None
    for mirror in KERNEL_MIRRORS:
        for attempt in range(MAX_RETRIES):
            try:
                await _run_git([
                    "git", "clone", "--bare", "--depth", str(depth),
                    "--filter=blob:none", mirror, local_path,
                ])
                return
            except RuntimeError as e:
                last_err = e
                if os.path.exists(local_path):
                    import shutil
                    shutil.rmtree(local_path, ignore_errors=True)
                if attempt < MAX_RETRIES - 1:
                    await asyncio.sleep(2)
        logger.warning("Mirror %s failed, trying next", mirror)
    raise RuntimeError(f"All mirrors failed: {last_err}")


async def fetch_kernel_log(
    subsystem: str,
    cache_dir: str = ".cache/kernel",
    depth: int = DEFAULT_DEPTH,
    limit: int = 30,
) -> list[str]:
    """Fetch recent commits touching a subsystem path as git-log lines."""
    if subsystem not in SUBSYSTEM_PATHS:
        raise ValueError(f"Unknown subsystem: {subsystem}")

    local_path = os.path.join(cache_dir, "linux.git")
    await _clone_or_fetch(local_path, depth)

    path = SUBSYSTEM_PATHS[subsystem]
    output = await _run_git([
        "git", "log", f"--format={GIT_LOG_FMT}", f"-{limit}",
        "--all", "--", path,
    ], cwd=local_path)

    return [line for line in output.strip().splitlines() if line]


async def fetch_all_kernel_logs(
    cache_dir: str = ".cache/kernel",
    depth: int = DEFAULT_DEPTH,
    limit: int = 30,
) -> dict[str, list[str]]:
    """Fetch commit logs for all subsystems. Returns {subsystem: [lines]}."""
    local_path = os.path.join(cache_dir, "linux.git")
    await _clone_or_fetch(local_path, depth)

    results = {}
    for subsystem in SUBSYSTEM_PATHS:
        try:
            path = SUBSYSTEM_PATHS[subsystem]
            output = await _run_git([
                "git", "log", f"--format={GIT_LOG_FMT}", f"-{limit}",
                "--all", "--", path,
            ], cwd=local_path)
            results[subsystem] = [
                ln for ln in output.strip().splitlines() if ln
            ]
        except Exception:
            logger.exception("Failed to fetch kernel/%s", subsystem)
            results[subsystem] = []
    return results

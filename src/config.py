"""Runtime configuration from environment variables."""

import os


def _int_env(name: str, default: int, minimum: int = 1) -> int:
    raw = os.environ.get(name)
    if raw is None or not str(raw).strip():
        return default
    try:
        v = int(str(raw).strip())
    except ValueError:
        return default
    return max(minimum, v)


def _path_env(name: str, default: str) -> str:
    raw = os.environ.get(name)
    if raw is None:
        return default
    s = raw.strip()
    return s if s else default


# SQLite database file path (relative to cwd or absolute).
TRACKER_DB_PATH = _path_env("TRACKER_DB_PATH", "tracker.db")

# APScheduler interval for automatic data refresh.
REFRESH_INTERVAL_MINUTES = _int_env("REFRESH_INTERVAL_MINUTES", 30, 1)

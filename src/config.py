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


def _comma_separated_list(name: str) -> list[str]:
    raw = os.environ.get(name)
    if raw is None or not str(raw).strip():
        return []
    return [x.strip() for x in str(raw).split(",") if x.strip()]


# SQLite database file path (relative to cwd or absolute).
TRACKER_DB_PATH = _path_env("TRACKER_DB_PATH", "tracker.db")

# APScheduler interval for automatic data refresh.
REFRESH_INTERVAL_MINUTES = _int_env("REFRESH_INTERVAL_MINUTES", 30, 1)


def _str_opt(name: str, default: str = "") -> str:
    raw = os.environ.get(name)
    if raw is None:
        return default
    s = raw.strip()
    return s


# Optional: POST JSON payload after refresh when new rows were inserted.
NOTIFY_WEBHOOK_URL = _str_opt("NOTIFY_WEBHOOK_URL")

# Optional SMTP (set host + NOTIFY_MAIL_TO to enable).
NOTIFY_SMTP_HOST = _str_opt("NOTIFY_SMTP_HOST")
NOTIFY_SMTP_PORT = _int_env("NOTIFY_SMTP_PORT", 587, 1)
NOTIFY_SMTP_USER = _str_opt("NOTIFY_SMTP_USER")
NOTIFY_SMTP_PASSWORD = _str_opt("NOTIFY_SMTP_PASSWORD")
NOTIFY_MAIL_FROM = _str_opt("NOTIFY_MAIL_FROM")
NOTIFY_MAIL_TO = _str_opt("NOTIFY_MAIL_TO")

# Topic/alert tuning.
TOPIC_ALERT_HEAT_THRESHOLD = _int_env("TOPIC_ALERT_HEAT_THRESHOLD", 12, 1)
DIGEST_DEFAULT_HOURS = _int_env("DIGEST_DEFAULT_HOURS", 24 * 7, 1)

# Optional: override torvalds/linux clone URLs (comma-separated), e.g. Chinese mirrors first.
# Empty → use built-in list in src/fetcher/git.py.
KERNEL_GIT_MIRRORS = _comma_separated_list("KERNEL_GIT_MIRRORS")

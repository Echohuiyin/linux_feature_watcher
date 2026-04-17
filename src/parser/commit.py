"""Parse GitHub API commit responses into Activity objects."""

from src.store.db import Activity


def parse_commits(commits_json: list[dict], subsystem: str) -> list[Activity]:
    """Parse a list of GitHub commit dicts into Activity objects."""
    return [_commit_to_activity(c, subsystem) for c in commits_json]


def _commit_to_activity(commit: dict, subsystem: str) -> Activity:
    info = commit.get("commit", {})
    return Activity(
        source="git",
        subsystem=subsystem,
        title=_extract_title(info),
        author=_extract_author(info),
        date=_extract_date(info),
        url=commit.get("html_url", ""),
        summary=_extract_summary(info),
        unique_id=commit.get("sha", ""),
    )


def _extract_title(commit_info: dict) -> str:
    message = commit_info.get("message", "")
    first_line = message.split("\n", 1)[0]
    return first_line.strip()


def _extract_author(commit_info: dict) -> str:
    author = commit_info.get("author", {})
    return author.get("name", "unknown")


def _extract_date(commit_info: dict) -> str:
    author = commit_info.get("author", {})
    return author.get("date", "")


def _extract_summary(commit_info: dict) -> str:
    message = commit_info.get("message", "")
    parts = message.split("\n", 1)
    if len(parts) > 1:
        return parts[1].strip()[:500]
    return ""

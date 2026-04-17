"""Parse git-log lines from lore.kernel.org repos into Activity objects.

Each line has format: sha|email|subject|iso_date
"""

from src.store.db import Activity

LORE_URL_TEMPLATE = "https://lore.kernel.org/linux-{subsystem}/{sha}"


def parse_lore_log(lines: list[str], subsystem: str) -> list[Activity]:
    """Parse lore git-log lines into Activity objects."""
    return [
        _line_to_activity(line, subsystem)
        for line in lines
        if _is_valid_line(line)
    ]


def _is_valid_line(line: str) -> bool:
    return line.count("|") >= 3


def _line_to_activity(line: str, subsystem: str) -> Activity:
    sha, author, title, date = _split_line(line)
    return Activity(
        source="lore",
        subsystem=subsystem,
        title=title.strip(),
        author=author.strip(),
        date=date.strip(),
        url=LORE_URL_TEMPLATE.format(subsystem=subsystem, sha=sha),
        summary="",
        unique_id=sha,
    )


def _split_line(line: str) -> tuple[str, str, str, str]:
    """Split a git-log line into (sha, author, title, date)."""
    parts = line.split("|", 3)
    return parts[0], parts[1], parts[2], parts[3]

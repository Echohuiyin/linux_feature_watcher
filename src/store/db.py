"""SQLite storage layer for kernel development activities."""

import sqlite3
from dataclasses import dataclass, asdict
from datetime import datetime
from typing import Optional


@dataclass
class Activity:
    source: str          # "lore" or "git"
    subsystem: str       # "mm" or "cxl"
    title: str
    author: str
    date: str            # ISO 8601
    url: str
    summary: str = ""
    unique_id: str = ""  # message_id or commit sha
    id: Optional[int] = None


_SCHEMA = """
CREATE TABLE IF NOT EXISTS activities (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source TEXT NOT NULL,
    subsystem TEXT NOT NULL,
    title TEXT NOT NULL,
    author TEXT NOT NULL,
    date TEXT NOT NULL,
    url TEXT NOT NULL,
    summary TEXT DEFAULT '',
    unique_id TEXT NOT NULL UNIQUE
);
CREATE INDEX IF NOT EXISTS idx_subsystem ON activities(subsystem);
CREATE INDEX IF NOT EXISTS idx_source ON activities(source);
CREATE INDEX IF NOT EXISTS idx_date ON activities(date DESC);
"""


def connect(db_path: str = "tracker.db") -> sqlite3.Connection:
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    return conn


def init_db(conn: sqlite3.Connection) -> None:
    conn.executescript(_SCHEMA)
    conn.commit()


def insert_activity(conn: sqlite3.Connection, act: Activity) -> bool:
    """Insert an activity. Returns True if inserted, False if duplicate."""
    try:
        conn.execute(
            "INSERT INTO activities "
            "(source, subsystem, title, author, date, url, summary, unique_id) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (act.source, act.subsystem, act.title, act.author,
             act.date, act.url, act.summary, act.unique_id),
        )
        conn.commit()
        return True
    except sqlite3.IntegrityError:
        return False


def insert_many(conn: sqlite3.Connection, activities: list[Activity]) -> int:
    """Insert multiple activities, skipping duplicates. Returns count inserted."""
    count = 0
    for act in activities:
        if insert_activity(conn, act):
            count += 1
    return count


def query_activities(
    conn: sqlite3.Connection,
    subsystem: Optional[str] = None,
    source: Optional[str] = None,
    limit: int = 50,
    offset: int = 0,
) -> list[Activity]:
    """Query activities with optional filters, ordered by date descending."""
    clauses, params = [], []
    if subsystem:
        clauses.append("subsystem = ?")
        params.append(subsystem)
    if source:
        clauses.append("source = ?")
        params.append(source)

    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    sql = (
        f"SELECT * FROM activities {where} "
        f"ORDER BY date DESC LIMIT ? OFFSET ?"
    )
    params.extend([limit, offset])
    rows = conn.execute(sql, params).fetchall()
    return [Activity(**dict(row)) for row in rows]


def count_activities(
    conn: sqlite3.Connection,
    subsystem: Optional[str] = None,
    source: Optional[str] = None,
) -> int:
    clauses, params = [], []
    if subsystem:
        clauses.append("subsystem = ?")
        params.append(subsystem)
    if source:
        clauses.append("source = ?")
        params.append(source)

    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    sql = f"SELECT COUNT(*) FROM activities {where}"
    return conn.execute(sql, params).fetchone()[0]


def get_stats(conn: sqlite3.Connection) -> dict:
    """Return activity counts grouped by subsystem and source."""
    rows = conn.execute(
        "SELECT subsystem, source, COUNT(*) as cnt "
        "FROM activities GROUP BY subsystem, source"
    ).fetchall()
    stats = {}
    for row in rows:
        key = f"{row['subsystem']}_{row['source']}"
        stats[key] = row["cnt"]
    stats["total"] = sum(r["cnt"] for r in rows)
    return stats

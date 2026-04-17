"""SQLite storage layer for kernel development activities."""

import re
import sqlite3
from dataclasses import dataclass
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

# Standalone FTS5 + triggers (content= external FTS is unreliable for MATCH on
# some SQLite builds; triggers keep the index explicit and portable).
_FTS_DDL = """
CREATE VIRTUAL TABLE IF NOT EXISTS activities_fts USING fts5(
    title, author, summary
);
DROP TRIGGER IF EXISTS activities_fts_ai;
DROP TRIGGER IF EXISTS activities_fts_ad;
DROP TRIGGER IF EXISTS activities_fts_au;
CREATE TRIGGER activities_fts_ai AFTER INSERT ON activities BEGIN
  INSERT INTO activities_fts(rowid, title, author, summary)
  VALUES (new.id, new.title, new.author, new.summary);
END;
CREATE TRIGGER activities_fts_ad AFTER DELETE ON activities BEGIN
  INSERT INTO activities_fts(activities_fts, rowid, title, author, summary)
  VALUES('delete', old.id, old.title, old.author, old.summary);
END;
CREATE TRIGGER activities_fts_au AFTER UPDATE ON activities BEGIN
  INSERT INTO activities_fts(activities_fts, rowid, title, author, summary)
  VALUES('delete', old.id, old.title, old.author, old.summary);
  INSERT INTO activities_fts(rowid, title, author, summary)
  VALUES (new.id, new.title, new.author, new.summary);
END;
"""


def connect(db_path: str = "tracker.db") -> sqlite3.Connection:
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    return conn


def init_db(conn: sqlite3.Connection) -> None:
    conn.executescript(_SCHEMA)
    conn.commit()
    _ensure_fts(conn)


def _fts_table_sql(conn: sqlite3.Connection) -> Optional[str]:
    row = conn.execute(
        "SELECT sql FROM sqlite_master WHERE type='table' AND name='activities_fts'"
    ).fetchone()
    return row[0] if row else None


def _ensure_fts(conn: sqlite3.Connection) -> None:
    sql = _fts_table_sql(conn)
    if sql and "content=" in sql.lower():
        conn.executescript(
            "DROP TRIGGER IF EXISTS activities_fts_ai;"
            "DROP TRIGGER IF EXISTS activities_fts_ad;"
            "DROP TRIGGER IF EXISTS activities_fts_au;"
            "DROP TABLE IF EXISTS activities_fts;"
        )
        conn.commit()
    conn.executescript(_FTS_DDL)
    conn.commit()
    n_act = conn.execute("SELECT COUNT(*) FROM activities").fetchone()[0]
    n_fts = conn.execute("SELECT COUNT(*) FROM activities_fts").fetchone()[0]
    if n_act > n_fts:
        conn.execute(
            "INSERT INTO activities_fts(rowid, title, author, summary) "
            "SELECT id, title, author, summary FROM activities "
            "WHERE id NOT IN (SELECT rowid FROM activities_fts)"
        )
        conn.commit()



def fts_match_expression(user_query: str) -> Optional[str]:
    """Build an FTS5 MATCH string from free text; None if nothing to search."""
    cleaned = re.sub(r'[^\w\s\u4e00-\u9fff.-]', ' ', user_query, flags=re.UNICODE)
    parts = [p for p in cleaned.split() if p]
    if not parts:
        return None
    escaped = []
    for p in parts:
        p = p.replace('"', '""')
        escaped.append(f'"{p}"')
    return " AND ".join(escaped)


def insert_activity(conn: sqlite3.Connection, act: Activity) -> bool:
    """Insert an activity. Returns True if inserted, False if duplicate."""
    return _insert_activity_row(conn, act) is not None


def _insert_activity_row(conn: sqlite3.Connection, act: Activity) -> Optional[Activity]:
    try:
        cur = conn.execute(
            "INSERT INTO activities "
            "(source, subsystem, title, author, date, url, summary, unique_id) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?) RETURNING id",
            (act.source, act.subsystem, act.title, act.author,
             act.date, act.url, act.summary, act.unique_id),
        )
        row = cur.fetchone()
        conn.commit()
        return Activity(
            source=act.source, subsystem=act.subsystem, title=act.title,
            author=act.author, date=act.date, url=act.url, summary=act.summary,
            unique_id=act.unique_id, id=row["id"],
        )
    except sqlite3.IntegrityError:
        conn.rollback()
        return None


def insert_many(conn: sqlite3.Connection, activities: list[Activity]) -> tuple[int, list[Activity]]:
    """Insert multiple activities, skipping duplicates. Returns (count, new rows with id)."""
    new: list[Activity] = []
    for act in activities:
        row = _insert_activity_row(conn, act)
        if row:
            new.append(row)
    return len(new), new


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


def search_activities(
    conn: sqlite3.Connection,
    fts_query: str,
    subsystem: Optional[str] = None,
    source: Optional[str] = None,
    limit: int = 50,
    offset: int = 0,
) -> list[Activity]:
    """Full-text search on title, author, summary via FTS5."""
    clauses = ["a.id IN (SELECT rowid FROM activities_fts WHERE activities_fts MATCH ?)"]
    params: list = [fts_query]
    if subsystem:
        clauses.append("a.subsystem = ?")
        params.append(subsystem)
    if source:
        clauses.append("a.source = ?")
        params.append(source)
    where = "WHERE " + " AND ".join(clauses)
    sql = (
        f"SELECT a.* FROM activities a {where} "
        f"ORDER BY a.date DESC LIMIT ? OFFSET ?"
    )
    params.extend([limit, offset])
    rows = conn.execute(sql, params).fetchall()
    return [Activity(**dict(row)) for row in rows]


def count_search_activities(
    conn: sqlite3.Connection,
    fts_query: str,
    subsystem: Optional[str] = None,
    source: Optional[str] = None,
) -> int:
    clauses = ["a.id IN (SELECT rowid FROM activities_fts WHERE activities_fts MATCH ?)"]
    params: list = [fts_query]
    if subsystem:
        clauses.append("a.subsystem = ?")
        params.append(subsystem)
    if source:
        clauses.append("a.source = ?")
        params.append(source)
    where = "WHERE " + " AND ".join(clauses)
    sql = f"SELECT COUNT(*) FROM activities a {where}"
    return conn.execute(sql, params).fetchone()[0]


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

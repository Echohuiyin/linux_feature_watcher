"""Topic-oriented storage and scoring helpers."""

from __future__ import annotations

import re
import sqlite3
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone
from typing import Optional

from src.store.db import Activity

_TOPIC_SCHEMA = """
CREATE TABLE IF NOT EXISTS threads (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    message_id TEXT NOT NULL UNIQUE,
    subsystem TEXT NOT NULL,
    author TEXT NOT NULL,
    subject TEXT NOT NULL,
    date TEXT NOT NULL,
    parent_message_id TEXT DEFAULT '',
    references_header TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS series (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    subsystem TEXT NOT NULL,
    series_key TEXT NOT NULL UNIQUE,
    base_subject TEXT NOT NULL,
    author TEXT NOT NULL,
    version INTEGER DEFAULT 1,
    patch_index INTEGER DEFAULT 0,
    patch_total INTEGER DEFAULT 0,
    is_rfc INTEGER DEFAULT 0,
    is_resend INTEGER DEFAULT 0,
    last_seen TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS topics (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    subsystem TEXT NOT NULL,
    title TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'open',
    series_id INTEGER,
    thread_root_id INTEGER,
    heat_score REAL NOT NULL DEFAULT 0,
    controversy_score REAL NOT NULL DEFAULT 0,
    progress_score REAL NOT NULL DEFAULT 0,
    summary TEXT DEFAULT '',
    event_count INTEGER DEFAULT 0,
    last_activity_date TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE(subsystem, series_id, thread_root_id),
    FOREIGN KEY(series_id) REFERENCES series(id),
    FOREIGN KEY(thread_root_id) REFERENCES threads(id)
);
CREATE TABLE IF NOT EXISTS topic_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    topic_id INTEGER NOT NULL,
    activity_id INTEGER NOT NULL UNIQUE,
    event_type TEXT NOT NULL,
    event_date TEXT NOT NULL,
    source TEXT NOT NULL,
    author TEXT NOT NULL,
    title TEXT NOT NULL,
    url TEXT NOT NULL,
    FOREIGN KEY(topic_id) REFERENCES topics(id),
    FOREIGN KEY(activity_id) REFERENCES activities(id)
);
CREATE TABLE IF NOT EXISTS subscriptions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    subsystem TEXT DEFAULT '',
    keyword TEXT DEFAULT '',
    min_heat REAL DEFAULT 0,
    min_controversy REAL DEFAULT 0,
    min_progress REAL DEFAULT 0,
    channel TEXT NOT NULL DEFAULT 'webhook',
    target TEXT NOT NULL DEFAULT '',
    cadence TEXT NOT NULL DEFAULT 'realtime',
    is_enabled INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS digests (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    subscription_id INTEGER NOT NULL,
    period_start TEXT NOT NULL,
    period_end TEXT NOT NULL,
    content TEXT NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY(subscription_id) REFERENCES subscriptions(id)
);
CREATE INDEX IF NOT EXISTS idx_topic_subsystem ON topics(subsystem);
CREATE INDEX IF NOT EXISTS idx_topic_heat ON topics(heat_score DESC);
CREATE INDEX IF NOT EXISTS idx_topic_updated ON topics(updated_at DESC);
CREATE INDEX IF NOT EXISTS idx_topic_events_topic ON topic_events(topic_id);
"""


@dataclass
class Topic:
    subsystem: str
    title: str
    status: str
    heat_score: float
    controversy_score: float
    progress_score: float
    summary: str
    event_count: int
    last_activity_date: str
    series_id: Optional[int] = None
    thread_root_id: Optional[int] = None
    id: Optional[int] = None


def init_topic_db(conn: sqlite3.Connection) -> None:
    conn.executescript(_TOPIC_SCHEMA)
    conn.commit()


def ingest_lore_topics(
    conn: sqlite3.Connection,
    subsystem: str,
    messages: list[dict],
    added_activities: list[Activity],
) -> list[int]:
    if not added_activities:
        return []
    msg_map = {m.get("message_id", ""): m for m in messages}
    changed: set[int] = set()
    for act in added_activities:
        msg = msg_map.get(act.unique_id, {})
        thread_id = _upsert_thread(conn, subsystem, msg, act)
        series_id = _upsert_series(conn, subsystem, msg, act)
        topic_id = _upsert_topic(conn, subsystem, act, thread_id, series_id)
        _insert_topic_event(conn, topic_id, act)
        _update_topic_metrics(conn, topic_id)
        changed.add(topic_id)
    conn.commit()
    return sorted(changed)


def ingest_git_topics(
    conn: sqlite3.Connection,
    subsystem: str,
    added_activities: list[Activity],
) -> list[int]:
    changed: set[int] = set()
    for act in added_activities:
        topic_id = _upsert_topic(conn, subsystem, act, None, None)
        _insert_topic_event(conn, topic_id, act)
        _update_topic_metrics(conn, topic_id)
        changed.add(topic_id)
    conn.commit()
    return sorted(changed)


def backfill_missing_topic_links(conn: sqlite3.Connection) -> int:
    """Link activities not yet in topic_events to topics (same rules as git ingest).

    Use when the DB had rows before topic ingest existed, or after failed topic steps.
    """
    rows = conn.execute(
        "SELECT * FROM activities WHERE id NOT IN (SELECT activity_id FROM topic_events)"
    ).fetchall()
    if not rows:
        return 0
    by_sub: dict[str, list[Activity]] = {}
    for row in rows:
        act = Activity(**dict(row))
        by_sub.setdefault(act.subsystem, []).append(act)
    n = 0
    for sub, acts in by_sub.items():
        ingest_git_topics(conn, sub, acts)
        n += len(acts)
    return n


def _topic_query_tokens(q: str) -> list[str]:
    cleaned = re.sub(r"[^\w\s\u4e00-\u9fff.-]", " ", q, flags=re.UNICODE)
    return [t for t in cleaned.split() if t]


def list_topics(
    conn: sqlite3.Connection,
    subsystem: Optional[str] = None,
    status: Optional[str] = None,
    q: Optional[str] = None,
    limit: int = 50,
    offset: int = 0,
) -> list[dict]:
    clauses, params = [], []
    if subsystem:
        clauses.append("subsystem = ?")
        params.append(subsystem)
    if status:
        clauses.append("status = ?")
        params.append(status)
    if q and q.strip():
        for tok in _topic_query_tokens(q):
            pat = f"%{tok.lower()}%"
            clauses.append("(LOWER(title) LIKE ? OR LOWER(summary) LIKE ?)")
            params.extend([pat, pat])
    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    sql = (
        f"SELECT * FROM topics {where} "
        "ORDER BY heat_score DESC, updated_at DESC LIMIT ? OFFSET ?"
    )
    rows = conn.execute(sql, [*params, limit, offset]).fetchall()
    return [dict(r) for r in rows]


def count_topics(
    conn: sqlite3.Connection,
    subsystem: Optional[str] = None,
    q: Optional[str] = None,
) -> int:
    clauses, params = [], []
    if subsystem:
        clauses.append("subsystem = ?")
        params.append(subsystem)
    if q and q.strip():
        for tok in _topic_query_tokens(q):
            pat = f"%{tok.lower()}%"
            clauses.append("(LOWER(title) LIKE ? OR LOWER(summary) LIKE ?)")
            params.extend([pat, pat])
    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    sql = f"SELECT COUNT(*) FROM topics {where}"
    return conn.execute(sql, params).fetchone()[0]


def get_topic_detail(conn: sqlite3.Connection, topic_id: int) -> Optional[dict]:
    topic = conn.execute(
        "SELECT * FROM topics WHERE id = ?", (topic_id,),
    ).fetchone()
    if not topic:
        return None
    events = conn.execute(
        "SELECT activity_id, event_type, event_date, source, author, title, url "
        "FROM topic_events WHERE topic_id = ? ORDER BY event_date DESC",
        (topic_id,),
    ).fetchall()
    payload = dict(topic)
    payload["events"] = [dict(e) for e in events]
    return payload


def list_hot_topics(conn: sqlite3.Connection, limit: int = 10) -> list[dict]:
    rows = conn.execute(
        "SELECT * FROM topics ORDER BY heat_score DESC, updated_at DESC LIMIT ?",
        (limit,),
    ).fetchall()
    return [dict(r) for r in rows]


def list_changed_topics(conn: sqlite3.Connection, since: str, limit: int = 50) -> list[dict]:
    rows = conn.execute(
        "SELECT * FROM topics WHERE updated_at >= ? "
        "ORDER BY updated_at DESC LIMIT ?",
        (since, limit),
    ).fetchall()
    return [dict(r) for r in rows]


def create_subscription(conn: sqlite3.Connection, data: dict) -> dict:
    now = _now_iso()
    cur = conn.execute(
        "INSERT INTO subscriptions "
        "(name, subsystem, keyword, min_heat, min_controversy, min_progress, "
        "channel, target, cadence, is_enabled, created_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) RETURNING *",
        (
            data.get("name", "default"),
            data.get("subsystem", ""),
            data.get("keyword", ""),
            float(data.get("min_heat", 0)),
            float(data.get("min_controversy", 0)),
            float(data.get("min_progress", 0)),
            data.get("channel", "webhook"),
            data.get("target", ""),
            data.get("cadence", "realtime"),
            int(bool(data.get("is_enabled", True))),
            now,
        ),
    )
    row = dict(cur.fetchone())
    conn.commit()
    return row


def list_subscriptions(conn: sqlite3.Connection) -> list[dict]:
    rows = conn.execute(
        "SELECT * FROM subscriptions ORDER BY id DESC",
    ).fetchall()
    return [dict(r) for r in rows]


def build_digest_for_subscription(
    conn: sqlite3.Connection, subscription: dict, hours: int = 24 * 7,
) -> str:
    since = _hours_ago_iso(hours)
    clauses = ["updated_at >= ?"]
    params: list = [since]
    if subscription.get("subsystem"):
        clauses.append("subsystem = ?")
        params.append(subscription["subsystem"])
    if subscription.get("keyword"):
        clauses.append("(title LIKE ? OR summary LIKE ?)")
        kw = f"%{subscription['keyword']}%"
        params.extend([kw, kw])
    clauses.append("heat_score >= ?")
    params.append(float(subscription.get("min_heat", 0)))
    clauses.append("controversy_score >= ?")
    params.append(float(subscription.get("min_controversy", 0)))
    clauses.append("progress_score >= ?")
    params.append(float(subscription.get("min_progress", 0)))
    where = " AND ".join(clauses)
    rows = conn.execute(
        f"SELECT id, subsystem, title, heat_score, controversy_score, "
        f"progress_score, updated_at FROM topics WHERE {where} "
        "ORDER BY heat_score DESC, updated_at DESC LIMIT 20",
        params,
    ).fetchall()
    lines = [f"Kernel Tracker digest ({hours}h)", ""]
    if not rows:
        lines.append("No matched topics.")
    for r in rows:
        lines.append(
            f"- [{r['subsystem']}] {r['title']} "
            f"(heat={r['heat_score']:.1f}, progress={r['progress_score']:.1f})",
        )
    return "\n".join(lines)


def save_digest(
    conn: sqlite3.Connection, subscription_id: int, hours: int, content: str,
) -> dict:
    end = _now_iso()
    start = _hours_ago_iso(hours)
    cur = conn.execute(
        "INSERT INTO digests (subscription_id, period_start, period_end, content, created_at) "
        "VALUES (?, ?, ?, ?, ?) RETURNING *",
        (subscription_id, start, end, content, end),
    )
    row = dict(cur.fetchone())
    conn.commit()
    return row


def _upsert_thread(
    conn: sqlite3.Connection, subsystem: str, msg: dict, act: Activity,
) -> Optional[int]:
    mid = msg.get("message_id") or act.unique_id
    if not mid:
        return None
    conn.execute(
        "INSERT INTO threads (message_id, subsystem, author, subject, date, parent_message_id, references_header) "
        "VALUES (?, ?, ?, ?, ?, ?, ?) "
        "ON CONFLICT(message_id) DO UPDATE SET "
        "author=excluded.author, subject=excluded.subject, date=excluded.date, "
        "parent_message_id=excluded.parent_message_id, references_header=excluded.references_header",
        (
            mid, subsystem, msg.get("from", act.author), msg.get("subject", act.title),
            msg.get("date", act.date), msg.get("in_reply_to", ""), msg.get("references", ""),
        ),
    )
    row = conn.execute("SELECT id FROM threads WHERE message_id = ?", (mid,)).fetchone()
    return row["id"] if row else None


def _upsert_series(
    conn: sqlite3.Connection, subsystem: str, msg: dict, act: Activity,
) -> Optional[int]:
    parsed = _parse_patch_subject(msg.get("subject", act.title))
    if not parsed["base_subject"]:
        return None
    author = _author_email(msg.get("from", act.author))
    series_key = f"{subsystem}|{author}|{parsed['base_subject']}"
    conn.execute(
        "INSERT INTO series (subsystem, series_key, base_subject, author, version, patch_index, "
        "patch_total, is_rfc, is_resend, last_seen) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?) "
        "ON CONFLICT(series_key) DO UPDATE SET "
        "version=MAX(series.version, excluded.version), "
        "patch_index=MAX(series.patch_index, excluded.patch_index), "
        "patch_total=MAX(series.patch_total, excluded.patch_total), "
        "is_rfc=MAX(series.is_rfc, excluded.is_rfc), "
        "is_resend=MAX(series.is_resend, excluded.is_resend), "
        "last_seen=excluded.last_seen",
        (
            subsystem, series_key, parsed["base_subject"], author, parsed["version"],
            parsed["patch_index"], parsed["patch_total"], parsed["is_rfc"],
            parsed["is_resend"], act.date or _now_iso(),
        ),
    )
    row = conn.execute("SELECT id FROM series WHERE series_key = ?", (series_key,)).fetchone()
    return row["id"] if row else None


def _upsert_topic(
    conn: sqlite3.Connection,
    subsystem: str,
    act: Activity,
    thread_id: Optional[int],
    series_id: Optional[int],
) -> int:
    title = _normalize_topic_title(act.title)
    now = _now_iso()
    if series_id:
        row = conn.execute(
            "SELECT id FROM topics WHERE subsystem = ? AND series_id = ?",
            (subsystem, series_id),
        ).fetchone()
    else:
        row = conn.execute(
            "SELECT id FROM topics WHERE subsystem = ? AND thread_root_id IS ? "
            "AND title = ?",
            (subsystem, thread_id, title),
        ).fetchone()
    if row:
        conn.execute(
            "UPDATE topics SET title = ?, last_activity_date = ?, updated_at = ? WHERE id = ?",
            (title, act.date, now, row["id"]),
        )
        return row["id"]
    cur = conn.execute(
        "INSERT INTO topics (subsystem, title, status, series_id, thread_root_id, "
        "last_activity_date, created_at, updated_at) "
        "VALUES (?, ?, 'open', ?, ?, ?, ?, ?) RETURNING id",
        (subsystem, title, series_id, thread_id, act.date, now, now),
    )
    return cur.fetchone()["id"]


def _insert_topic_event(conn: sqlite3.Connection, topic_id: int, act: Activity) -> None:
    if act.id is None:
        return
    conn.execute(
        "INSERT OR IGNORE INTO topic_events "
        "(topic_id, activity_id, event_type, event_date, source, author, title, url) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (topic_id, act.id, act.source, act.date, act.source, act.author, act.title, act.url),
    )


def _update_topic_metrics(conn: sqlite3.Connection, topic_id: int) -> None:
    rows = conn.execute(
        "SELECT event_date, source, author, title FROM topic_events WHERE topic_id = ?",
        (topic_id,),
    ).fetchall()
    if not rows:
        return
    event_count = len(rows)
    unique_authors = len({r["author"] for r in rows if r["author"]})
    recent_cutoff = _hours_ago_iso(24 * 7)
    recent_count = sum(1 for r in rows if (r["event_date"] or "") >= recent_cutoff)
    heat = min(100.0, event_count + (unique_authors * 1.5) + (recent_count * 2.0))
    controversy_hits = sum(
        1 for r in rows if re.search(r"\b(nack|revert|regression|broken|reject)\b", r["title"], re.I)
    )
    controversy = min(100.0, controversy_hits * 10 + max(0, event_count - 3))
    versions = [int(v) for v in re.findall(r"\bv(\d+)\b", " ".join(r["title"] for r in rows), re.I)]
    max_v = max(versions) if versions else 1
    has_git = any(r["source"] == "git" for r in rows)
    progress = min(100.0, 20 + (max_v * 10) + (30 if has_git else 0))
    status = "merged" if has_git else ("reviewing" if event_count > 1 else "open")
    summary = _build_topic_summary(rows, heat, controversy, progress, status)
    last_date = max((r["event_date"] or "") for r in rows)
    conn.execute(
        "UPDATE topics SET status = ?, heat_score = ?, controversy_score = ?, "
        "progress_score = ?, summary = ?, event_count = ?, last_activity_date = ?, updated_at = ? "
        "WHERE id = ?",
        (status, heat, controversy, progress, summary, event_count, last_date, _now_iso(), topic_id),
    )


def _build_topic_summary(
    rows: list[sqlite3.Row], heat: float, controversy: float, progress: float, status: str,
) -> str:
    last = max(rows, key=lambda r: r["event_date"] or "")
    return (
        f"{status}: {len(rows)} events, heat={heat:.1f}, "
        f"controversy={controversy:.1f}, progress={progress:.1f}; "
        f"latest by {last['author']} ({last['source']})."
    )


def _parse_patch_subject(subject: str) -> dict:
    head_tags = " ".join(re.findall(r"\[([^\]]+)\]", subject))
    cleaned = re.sub(r"\[[^\]]+\]", "", subject).strip()
    version = _int_or_default(re.search(r"\bv(\d+)\b", head_tags, re.I), 1)
    ratio = re.search(r"\b(\d+)/(\d+)\b", head_tags)
    patch_index, patch_total = (int(ratio.group(1)), int(ratio.group(2))) if ratio else (0, 0)
    return {
        "base_subject": _normalize_topic_title(cleaned),
        "version": version,
        "patch_index": patch_index,
        "patch_total": patch_total,
        "is_rfc": int("rfc" in head_tags.lower()),
        "is_resend": int("resend" in head_tags.lower()),
    }


def _int_or_default(match: Optional[re.Match], default: int) -> int:
    if not match:
        return default
    try:
        return int(match.group(1))
    except (TypeError, ValueError):
        return default


def _normalize_topic_title(title: str) -> str:
    t = re.sub(r"\[[^\]]+\]", "", title)
    return " ".join(t.split()).strip().lower()


def _author_email(author: str) -> str:
    m = re.search(r"<([^>]+)>", author)
    return (m.group(1) if m else author).strip().lower()


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _hours_ago_iso(hours: int) -> str:
    return (datetime.now(timezone.utc) - timedelta(hours=hours)).isoformat()


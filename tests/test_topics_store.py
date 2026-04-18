"""Tests for topic-level storage helpers."""

import sqlite3

from src.store.db import Activity, init_db, insert_many
from src.store.topics import (
    ingest_lore_topics, ingest_git_topics, list_topics, list_hot_topics,
    create_subscription, list_subscriptions, build_digest_for_subscription,
    backfill_missing_topic_links,
)


def _activity(**overrides) -> Activity:
    base = dict(
        source="lore",
        subsystem="mm",
        title="[PATCH v2 1/2] mm: improve reclaim",
        author="Dev <dev@kernel.org>",
        date="2026-04-17T10:00:00+00:00",
        url="https://lore.kernel.org/linux-mm/abc@test/",
        unique_id="abc@test",
        summary="",
    )
    base.update(overrides)
    return Activity(**base)


def test_ingest_lore_topics_and_scores():
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    init_db(conn)
    _, added = insert_many(conn, [_activity()])
    changed = ingest_lore_topics(conn, "mm", [{
        "message_id": "abc@test",
        "from": "Dev <dev@kernel.org>",
        "subject": "[PATCH v2 1/2] mm: improve reclaim",
        "date": "Fri, 17 Apr 2026 10:00:00 +0000",
        "in_reply_to": "",
        "references": "",
    }], added)
    assert changed
    topics = list_topics(conn)
    assert len(topics) == 1
    assert topics[0]["heat_score"] >= 1
    conn.close()


def test_ingest_git_topics():
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    init_db(conn)
    _, added = insert_many(conn, [_activity(source="git", unique_id="sha1", title="mm: merge test")])
    changed = ingest_git_topics(conn, "mm", added)
    assert changed
    hot = list_hot_topics(conn, limit=3)
    assert hot
    conn.close()


def test_backfill_creates_topics_for_orphan_activities():
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    init_db(conn)
    insert_many(conn, [_activity(source="git", unique_id="sha-only", title="mm: orphan commit")])
    assert list_topics(conn) == []
    n = backfill_missing_topic_links(conn)
    assert n == 1
    topics = list_topics(conn)
    assert len(topics) == 1
    conn.close()


def test_subscriptions_and_digest():
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    init_db(conn)
    _, added = insert_many(conn, [_activity(source="git", unique_id="sha2", title="mm: merge test")])
    ingest_git_topics(conn, "mm", added)
    sub = create_subscription(conn, {"name": "weekly", "subsystem": "mm"})
    assert sub["name"] == "weekly"
    all_subs = list_subscriptions(conn)
    assert len(all_subs) == 1
    digest = build_digest_for_subscription(conn, sub, hours=24 * 30)
    assert "Kernel Tracker digest" in digest
    conn.close()


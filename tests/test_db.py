"""Tests for the SQLite storage layer."""

import sqlite3
import pytest
from src.store.db import (
    Activity, connect, init_db, insert_activity,
    insert_many, query_activities, count_activities, get_stats,
    search_activities, count_search_activities, fts_match_expression,
)


@pytest.fixture
def db():
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    init_db(conn)
    yield conn
    conn.close()


def _make_activity(**overrides) -> Activity:
    defaults = dict(
        source="lore", subsystem="mm", title="Fix page fault handling",
        author="dev@kernel.org", date="2026-04-17T10:00:00Z",
        url="https://lore.kernel.org/linux-mm/123", summary="A fix",
        unique_id="msg-001",
    )
    defaults.update(overrides)
    return Activity(**defaults)


class TestInitDb:
    def test_creates_table(self, db):
        tables = db.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
        ).fetchall()
        names = [t["name"] for t in tables]
        assert "activities" in names

    def test_idempotent(self, db):
        init_db(db)
        count = db.execute(
            "SELECT COUNT(*) FROM sqlite_master WHERE name='activities'"
        ).fetchone()[0]
        assert count == 1


class TestInsertActivity:
    def test_insert_returns_true(self, db):
        act = _make_activity()
        assert insert_activity(db, act) is True

    def test_duplicate_returns_false(self, db):
        act = _make_activity()
        insert_activity(db, act)
        assert insert_activity(db, act) is False

    def test_inserted_data_retrievable(self, db):
        act = _make_activity()
        insert_activity(db, act)
        row = db.execute("SELECT * FROM activities").fetchone()
        assert row["title"] == "Fix page fault handling"
        assert row["subsystem"] == "mm"


class TestInsertMany:
    def test_insert_multiple(self, db):
        activities = [
            _make_activity(unique_id="a1"),
            _make_activity(unique_id="a2"),
            _make_activity(unique_id="a3"),
        ]
        n, _ = insert_many(db, activities)
        assert n == 3

    def test_skips_duplicates(self, db):
        activities = [
            _make_activity(unique_id="a1"),
            _make_activity(unique_id="a1"),
            _make_activity(unique_id="a2"),
        ]
        n, _ = insert_many(db, activities)
        assert n == 2


class TestQueryActivities:
    def test_returns_all(self, db):
        insert_many(db, [
            _make_activity(unique_id="a1"),
            _make_activity(unique_id="a2"),
        ])
        results = query_activities(db)
        assert len(results) == 2

    def test_filter_by_subsystem(self, db):
        insert_many(db, [
            _make_activity(unique_id="a1", subsystem="mm"),
            _make_activity(unique_id="a2", subsystem="cxl"),
        ])
        results = query_activities(db, subsystem="cxl")
        assert len(results) == 1
        assert results[0].subsystem == "cxl"

    def test_filter_by_source(self, db):
        insert_many(db, [
            _make_activity(unique_id="a1", source="lore"),
            _make_activity(unique_id="a2", source="git"),
        ])
        results = query_activities(db, source="git")
        assert len(results) == 1
        assert results[0].source == "git"

    def test_pagination(self, db):
        for i in range(10):
            insert_activity(db, _make_activity(unique_id=f"a{i}"))
        page1 = query_activities(db, limit=3, offset=0)
        page2 = query_activities(db, limit=3, offset=3)
        assert len(page1) == 3
        assert len(page2) == 3
        assert page1[0].unique_id != page2[0].unique_id

    def test_ordered_by_date_desc(self, db):
        insert_many(db, [
            _make_activity(unique_id="old", date="2026-01-01T00:00:00Z"),
            _make_activity(unique_id="new", date="2026-04-17T00:00:00Z"),
        ])
        results = query_activities(db)
        assert results[0].date > results[1].date


class TestCountActivities:
    def test_count_all(self, db):
        insert_many(db, [
            _make_activity(unique_id="a1"),
            _make_activity(unique_id="a2"),
        ])
        assert count_activities(db) == 2

    def test_count_filtered(self, db):
        insert_many(db, [
            _make_activity(unique_id="a1", subsystem="mm"),
            _make_activity(unique_id="a2", subsystem="cxl"),
            _make_activity(unique_id="a3", subsystem="mm"),
        ])
        assert count_activities(db, subsystem="mm") == 2


class TestGetStats:
    def test_stats_grouping(self, db):
        insert_many(db, [
            _make_activity(unique_id="a1", subsystem="mm", source="lore"),
            _make_activity(unique_id="a2", subsystem="mm", source="git"),
            _make_activity(unique_id="a3", subsystem="cxl", source="lore"),
        ])
        stats = get_stats(db)
        assert stats["mm_lore"] == 1
        assert stats["mm_git"] == 1
        assert stats["cxl_lore"] == 1
        assert stats["total"] == 3

    def test_empty_stats(self, db):
        stats = get_stats(db)
        assert stats["total"] == 0


class TestFtsSearch:
    def test_fts_match_expression(self):
        assert fts_match_expression("hello world") == (
            '("hello" OR hello*) AND ("world" OR world*)'
        )
        assert fts_match_expression('say "hi"') is not None
        assert fts_match_expression("   ") is None

    def test_search_finds_title(self, db):
        insert_many(db, [
            _make_activity(unique_id="a1", title="unique elephant patch"),
            _make_activity(unique_id="a2", title="other work"),
        ])
        results = search_activities(db, "elephant")
        assert len(results) == 1
        assert "elephant" in results[0].title

    def test_search_prefix_fuzzy(self, db):
        insert_many(db, [
            _make_activity(unique_id="a1", title="unique elephants patch"),
            _make_activity(unique_id="a2", title="other work"),
        ])
        results = search_activities(db, "elephant")
        assert len(results) == 1
        assert "elephants" in results[0].title

    def test_search_like_fallback(self, db):
        insert_many(db, [
            _make_activity(unique_id="a1", title="weird_x_y_z_token"),
            _make_activity(unique_id="a2", title="plain"),
        ])
        results = search_activities(db, "x_y_z")
        assert len(results) == 1

    def test_search_respects_subsystem(self, db):
        insert_many(db, [
            _make_activity(unique_id="a1", title="mm shared keyword", subsystem="mm"),
            _make_activity(unique_id="a2", title="cxl shared keyword", subsystem="cxl"),
        ])
        mm_only = search_activities(db, "shared", subsystem="mm")
        assert len(mm_only) == 1
        assert mm_only[0].subsystem == "mm"

    def test_count_search(self, db):
        insert_many(db, [
            _make_activity(unique_id="a1", title="alpha beta"),
            _make_activity(unique_id="a2", title="alpha gamma"),
        ])
        assert count_search_activities(db, "alpha") == 2

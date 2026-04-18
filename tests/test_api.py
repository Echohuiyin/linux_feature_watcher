"""Tests for FastAPI API routes."""

import sqlite3
import pytest
from unittest.mock import patch, AsyncMock
from fastapi import FastAPI
from fastapi.testclient import TestClient

from src.api.routes import router
from src.store.db import init_db, insert_many, Activity, connect
from src.store.topics import ingest_git_topics


@pytest.fixture
def app_client(tmp_path):
    db_path = str(tmp_path / "test.db")
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    init_db(conn)
    _, added = insert_many(conn, [
        Activity(source="lore", subsystem="mm", title="mm patch 1",
                 author="alice", date="2026-04-17T10:00:00Z",
                 url="https://lore/1", unique_id="lore-mm-1"),
        Activity(source="lore", subsystem="cxl", title="cxl discussion",
                 author="bob", date="2026-04-16T08:00:00Z",
                 url="https://lore/2", unique_id="lore-cxl-1"),
        Activity(source="git", subsystem="mm", title="mm: fix alloc",
                 author="carol", date="2026-04-15T12:00:00Z",
                 url="https://git.kernel.org/1", unique_id="sha-mm-1"),
    ])
    ingest_git_topics(conn, "mm", [a for a in added if a.source == "git"])
    conn.close()

    app = FastAPI()
    app.include_router(router)

    with patch("src.api.routes.DB_PATH", db_path):
        yield TestClient(app)


class TestListActivities:
    def test_returns_all(self, app_client):
        resp = app_client.get("/api/activities")
        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] == 3
        assert len(data["items"]) == 3

    def test_filter_subsystem(self, app_client):
        resp = app_client.get("/api/activities?subsystem=mm")
        data = resp.json()
        assert data["total"] == 2
        assert all(a["subsystem"] == "mm" for a in data["items"])

    def test_filter_source(self, app_client):
        resp = app_client.get("/api/activities?source=lore")
        data = resp.json()
        assert data["total"] == 2
        assert all(a["source"] == "lore" for a in data["items"])

    def test_pagination(self, app_client):
        resp = app_client.get("/api/activities?limit=2&offset=0")
        data = resp.json()
        assert len(data["items"]) == 2
        assert data["total"] == 3

    def test_ordered_by_date(self, app_client):
        resp = app_client.get("/api/activities")
        items = resp.json()["items"]
        dates = [a["date"] for a in items]
        assert dates == sorted(dates, reverse=True)

    def test_invalid_subsystem(self, app_client):
        resp = app_client.get("/api/activities?subsystem=invalid")
        assert resp.status_code == 422

    def test_search_q(self, app_client):
        resp = app_client.get("/api/activities?q=patch")
        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] >= 1
        assert any("patch" in (a.get("title") or "").lower() for a in data["items"])

    def test_search_empty_tokens(self, app_client):
        resp = app_client.get("/api/activities?q=+++")
        assert resp.status_code == 200
        assert resp.json()["total"] == 0


class TestStats:
    def test_returns_stats(self, app_client):
        resp = app_client.get("/api/stats")
        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] == 3
        assert data["mm_lore"] == 1
        assert data["mm_git"] == 1
        assert data["cxl_lore"] == 1


class TestRefresh:
    def test_refresh_endpoint(self, app_client):
        mock_refresh = AsyncMock(return_value=5)
        with patch("src.api.routes.refresh_mod.refresh_all", mock_refresh):
            resp = app_client.post("/api/refresh")
        assert resp.status_code == 200
        assert resp.json()["inserted"] == 5


class TestTopics:
    def test_topics_list(self, app_client):
        resp = app_client.get("/api/topics")
        assert resp.status_code == 200
        data = resp.json()
        assert "items" in data

    def test_topics_search_fuzzy(self, app_client):
        resp = app_client.get("/api/topics?q=alloc")
        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] >= 1
        assert any("alloc" in (t.get("title") or "").lower() for t in data["items"])

    def test_topics_hot(self, app_client):
        resp = app_client.get("/api/topics/hot?limit=5")
        assert resp.status_code == 200
        assert "items" in resp.json()

    def test_topics_changed(self, app_client):
        resp = app_client.get("/api/topics/changed?since=2000-01-01T00:00:00+00:00")
        assert resp.status_code == 200
        assert "items" in resp.json()


class TestSubscriptions:
    def test_create_and_list_subscription(self, app_client):
        create = app_client.post("/api/subscriptions", json={
            "name": "mm hot",
            "subsystem": "mm",
            "min_heat": 1,
            "channel": "webhook",
            "target": "https://example.com/hook",
        })
        assert create.status_code == 200
        assert create.json()["item"]["name"] == "mm hot"
        items = app_client.get("/api/subscriptions").json()["items"]
        assert any(it["name"] == "mm hot" for it in items)

    def test_build_digest(self, app_client):
        created = app_client.post("/api/subscriptions", json={"name": "digest"}).json()["item"]
        resp = app_client.post(f"/api/subscriptions/{created['id']}/digest?hours=24")
        assert resp.status_code == 200
        assert resp.json()["item"]["subscription_id"] == created["id"]

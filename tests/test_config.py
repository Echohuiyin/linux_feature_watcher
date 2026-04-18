"""Tests for src.config."""

import importlib
import os


def _reload_config(monkeypatch, **env):
    for k in list(os.environ):
        if k in ("TRACKER_DB_PATH", "REFRESH_INTERVAL_MINUTES", "KERNEL_GIT_MIRRORS"):
            monkeypatch.delenv(k, raising=False)
    for key, value in env.items():
        monkeypatch.setenv(key, value)
    import src.config as cfg

    importlib.reload(cfg)
    return cfg


def test_defaults(monkeypatch):
    cfg = _reload_config(monkeypatch)
    assert cfg.TRACKER_DB_PATH == "tracker.db"
    assert cfg.REFRESH_INTERVAL_MINUTES == 30


def test_tracker_db_path(monkeypatch):
    cfg = _reload_config(monkeypatch, TRACKER_DB_PATH="/tmp/x.db")
    assert cfg.TRACKER_DB_PATH == "/tmp/x.db"


def test_tracker_db_path_empty_falls_back(monkeypatch):
    cfg = _reload_config(monkeypatch, TRACKER_DB_PATH="   ")
    assert cfg.TRACKER_DB_PATH == "tracker.db"


def test_refresh_interval(monkeypatch):
    cfg = _reload_config(monkeypatch, REFRESH_INTERVAL_MINUTES="15")
    assert cfg.REFRESH_INTERVAL_MINUTES == 15


def test_refresh_interval_invalid_uses_default(monkeypatch):
    cfg = _reload_config(monkeypatch, REFRESH_INTERVAL_MINUTES="not-a-number")
    assert cfg.REFRESH_INTERVAL_MINUTES == 30


def test_refresh_interval_minimum_one(monkeypatch):
    cfg = _reload_config(monkeypatch, REFRESH_INTERVAL_MINUTES="0")
    assert cfg.REFRESH_INTERVAL_MINUTES == 1


def test_kernel_git_mirrors_default_empty(monkeypatch):
    cfg = _reload_config(monkeypatch)
    assert cfg.KERNEL_GIT_MIRRORS == []


def test_kernel_git_mirrors_comma_separated(monkeypatch):
    cfg = _reload_config(
        monkeypatch,
        KERNEL_GIT_MIRRORS=" https://a.example/linux.git , https://b.example/linux.git ",
    )
    assert cfg.KERNEL_GIT_MIRRORS == [
        "https://a.example/linux.git",
        "https://b.example/linux.git",
    ]

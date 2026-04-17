# 项目进度

## 快照

| 项 | 值 |
|---|---|
| 源码（`src/**/*.py`） | ~990 / 2000 行 |
| 测试 | `pytest tests/` 本地全绿 |
| 部署 | Docker Compose 或本地 `uvicorn` |

## 已实现能力（相对初版）

- **抓取**：lore / kernel 均走 git；lore 链接基于 **Message-ID**；kernel **多镜像** fallback。  
- **存储与查询**：SQLite + **FTS5**（`activities_fts` + 触发器）；API `q=` 与首页搜索。  
- **配置**：`TRACKER_DB_PATH`、`REFRESH_INTERVAL_MINUTES`（`src/config.py`）。  
- **通知**：`NOTIFY_WEBHOOK_URL`、可选 SMTP（`src/api/notify.py`）。  
- **运维**：`Dockerfile`、`docker-compose.yml`、**一键** `./scripts/deploy.sh`、`scripts/warmup.sh`。

## 规格（`spec.md`）对照

| 要求 | 说明 |
|---|---|
| ≤2K 行源码、函数 ≤50 行 | 当前满足 |
| 模块有测试 | 各层均有测试 |
| 分层解耦 | fetcher / parser / store / api / app |

## 文档索引

- 部署与一键脚本：**[`README.md`](README.md)**  
- 架构细节：本目录 [`design.md`](design.md)  
- 原始约束：[`spec.md`](spec.md)

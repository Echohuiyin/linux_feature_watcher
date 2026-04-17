# Kernel Tracker

一个小工具：追踪 Linux **MM/CXL** 开发动态。

## 1 分钟上手（推荐）

前提：机器已安装 Docker（`docker compose` 或 `docker-compose`）。

```bash
./scripts/deploy.sh
```

启动后打开：`http://localhost:8000`

说明：
- 首次启动会拉取数据，通常 1-3 分钟
- 数据库存放在 Docker 卷 `tracker-data`
- git 缓存在 Docker 卷 `tracker-cache`

## 本地运行（不用 Docker）

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn src.app:app --host 0.0.0.0 --port 8000
```

测试：

```bash
python3 -m pytest tests/ -q
```

## 常用 API

- `GET /api/activities`：活动列表（支持 `q` 搜索）
- `GET /api/stats`：统计
- `POST /api/refresh`：手动刷新

接口文档：`http://localhost:8000/docs`

## 常用环境变量

- `TRACKER_DB_PATH`：数据库路径（默认 `tracker.db`）
- `REFRESH_INTERVAL_MINUTES`：自动刷新间隔分钟（默认 `30`）
- `NOTIFY_WEBHOOK_URL`：可选，新增数据后发 Webhook
- `NOTIFY_SMTP_*`：可选，邮件通知

完整变量见 `src/config.py`。

## 常见问题

- `docker: not found`：先安装 Docker Desktop/Engine
- lore 网页 403：正常，程序使用 git 抓取，不依赖网页

## 其他文档

- `design.md`：架构说明
- `progress.md`：进度与约束对照
- `spec.md`：原始规格

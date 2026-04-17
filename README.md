# Kernel Tracker

追踪 Linux **MM** 与 **CXL** 子系统进展：从 lore public-inbox（git）与 `torvalds/linux`（git log）抓取数据，SQLite 存储，Web 浏览、筛选与 **FTS 全文搜索**。

---

## 一键部署（推荐）

**依赖**：已安装 [Docker](https://docs.docker.com/get-docker/) 与 [Compose 插件](https://docs.docker.com/compose/install/)（`docker compose` 命令可用）。

克隆本仓库后，在**仓库根目录**执行：

```bash
./scripts/deploy.sh
```

（也可在克隆后一行完成：`cd rtc_test && ./scripts/deploy.sh`，目录名按实际仓库路径调整。）

等价于：

```bash
docker compose up -d --build
```

- 首次构建并启动后，访问 **http://localhost:8000**  
- 数据库在卷 `tracker-data` → 容器内 `/data/tracker.db`；git 缓存在 `tracker-cache` → `/app/.cache`  
- 首次拉取 lore/kernel 约 **1–3 分钟**，属正常

修改对外端口：编辑 `docker-compose.yml` 中 `ports`（如 `"8080:8000"`）。

---

## 本地开发（可选）

**依赖**：Python **3.10+**、`git`、网络可达 lore / kernel 镜像。

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
uvicorn src.app:app --host 0.0.0.0 --port 8000
```

测试：`python3 -m pytest tests/ -q`

可选预热缓存（缩短首次克隆等待）：`./scripts/warmup.sh`

---

## 环境变量（摘要）

| 变量 | 默认 | 说明 |
|---|---|---|
| `TRACKER_DB_PATH` | `tracker.db` | SQLite 路径 |
| `REFRESH_INTERVAL_MINUTES` | `30` | 定时刷新间隔（分钟，≥1） |
| `NOTIFY_WEBHOOK_URL` | 空 | 有新条目时 `POST` JSON |
| `NOTIFY_SMTP_HOST` 等 | 空 | 可选邮件通知（见 `src/config.py`） |

完整列表与 SMTP 字段见 `src/config.py`。

---

## API 摘要

| 方法 | 路径 | 说明 |
|---|---|---|
| `GET` | `/api/activities` | `q` 全文搜索；`subsystem` `source`；`limit` `offset` |
| `GET` | `/api/stats` | 统计 |
| `POST` | `/api/refresh` | 手动刷新，返回 `inserted` |

交互式文档：`http://localhost:8000/docs`

---

## 常见问题

- **lore 网页 403 / Anubis**：应用走 **git clone**，不依赖 HTTP 页面。  
- **kernel 克隆失败**：多镜像顺序尝试（含 `git://` 与 edge kernel）；lore 仍可单独入库。  
- **清空数据**：删 `tracker.db`（或 Docker 卷）；删 `.cache` 会强制下次重新克隆。

---

## 其他文档

| 文件 | 内容 |
|---|---|
| [`design.md`](design.md) | 架构、数据流、模块职责 |
| [`progress.md`](progress.md) | 演进与规格对照 |
| [`spec.md`](spec.md) | 原始约束 |

## 许可

学习/演示用途。

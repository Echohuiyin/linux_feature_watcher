# Kernel Tracker

一个轻量级 Web 应用，**实时追踪 Linux 内核 MM（内存管理）和 CXL（Compute Express Link）子系统在社区的开发进展**。

- 从 **lore.kernel.org** 邮件列表归档抓取最新 patch 与讨论
- 从 **kernel.org / GitHub** 的 torvalds/linux 仓库抓取已合入的 commit
- 提供统一的 Web 界面浏览、过滤、手动刷新

## 功能特性

- 双数据源并发抓取（lore 邮件列表 + 主线 git 仓库）
- 深色主题响应式 Web 界面，支持按子系统 / 来源过滤与 **全文搜索**（SQLite FTS5）
- 活动分页展示、统计面板、手动刷新按钮
- 定时任务默认每 30 分钟自动刷新（可用环境变量调整）
- 失败源不影响其他源（graceful degradation），TLS/超时自动重试
- 可选 **Webhook / SMTP**：有新条目时推送（见环境变量）

## 系统要求

- Linux / macOS / WSL2
- Python **3.10+**
- `git` 可执行文件（用于绕过 lore 的 Anubis 反爬虫保护）
- 能访问 `lore.kernel.org`（git 协议）和 `git.kernel.org` 或 `github.com`

## 部署与启动

### 1. 安装依赖

```bash
cd rtc_test
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

> 若 Ubuntu 上 `python3 -m venv` 失败提示 `ensurepip is not available`：
>
> ```bash
> python3 -m venv --without-pip .venv
> source .venv/bin/activate
> curl -sS https://bootstrap.pypa.io/get-pip.py | python3
> pip install -r requirements.txt
> ```

### 2. 运行测试（可选，但推荐）

```bash
python3 -m pytest tests/ -v
```

应看到 **80 passed**（或当前仓库测试总数）。

### 3. 启动服务

```bash
uvicorn src.app:app --host 0.0.0.0 --port 8000
```

首次启动会触发一次数据抓取（lore 是浅克隆 public-inbox 仓库，kernel 是浅克隆 torvalds/linux），大约 1–3 分钟；之后按 `REFRESH_INTERVAL_MINUTES`（默认 30）自动增量刷新。

### 4. 访问

浏览器打开：

```
http://localhost:8000
```

API 文档自动生成于：

```
http://localhost:8000/docs
```

## Web 界面

| 区域 | 说明 |
|---|---|
| Header | 搜索框（标题/作者/摘要 FTS）、子系统过滤、来源过滤、手动 Refresh |
| 主列表 | 活动条目，按日期倒序，点击标题跳转到原 patch/commit |
| 右侧面板 | 统计卡片：总数、MM（lore/git）、CXL（lore/git） |
| 底部 | 分页控制 |

## REST API

| 方法 | 路径 | 说明 |
|---|---|---|
| `GET`  | `/api/activities` | 查询活动。参数：`q`（全文搜索）、`subsystem=mm\|cxl`、`source=lore\|git`、`limit`（1-200）、`offset` |
| `GET`  | `/api/stats`      | 返回分子系统/来源的统计数据与总数 |
| `POST` | `/api/refresh`    | 手动触发一次数据刷新（同步返回新增条目数） |

示例：

```bash
curl http://localhost:8000/api/stats
curl 'http://localhost:8000/api/activities?subsystem=cxl&limit=5'
curl -X POST http://localhost:8000/api/refresh
```

## 环境变量

| 变量 | 默认值 | 说明 |
|---|---|---|
| `TRACKER_DB_PATH` | `tracker.db` | SQLite 数据库路径（相对工作目录或绝对路径） |
| `REFRESH_INTERVAL_MINUTES` | `30` | 定时刷新间隔（分钟，最小为 1；非法值回退为默认） |
| `NOTIFY_WEBHOOK_URL` | （空） | 若设置，则在每次刷新写入新条目后对该 URL 发起 `POST`（JSON 事件负载） |
| `NOTIFY_SMTP_HOST` | （空） | 若与 `NOTIFY_MAIL_TO` 同时设置，则发送邮件摘要（典型配合 `NOTIFY_SMTP_USER` / `NOTIFY_SMTP_PASSWORD` 与 587 + STARTTLS） |
| `NOTIFY_SMTP_PORT` | `587` | SMTP 端口 |
| `NOTIFY_SMTP_USER` / `NOTIFY_SMTP_PASSWORD` | （空） | SMTP 认证（可选，视中继要求） |
| `NOTIFY_MAIL_FROM` / `NOTIFY_MAIL_TO` | （空） | 发件人 / 收件人 |

示例：

```bash
REFRESH_INTERVAL_MINUTES=15 TRACKER_DB_PATH=/var/lib/tracker.db uvicorn src.app:app --host 0.0.0.0 --port 8000
```

### Docker

```bash
docker compose up --build
```

数据库与 `.cache` 通过 `docker-compose.yml` 中的卷挂载到容器内 `/data` 与 `/app/.cache`。

### 预热缓存（可选）

在首次打开页面前预先克隆 lore / kernel 缓存，缩短第一次请求的等待时间：

```bash
./scripts/warmup.sh
```

## 项目布局

```
rtc_test/
├── README.md              # 本文件
├── design.md              # 架构设计
├── progress.md            # 进度与迭代记录
├── spec.md                # 原始规格
├── requirements.txt
├── Dockerfile
├── docker-compose.yml
├── scripts/
│   └── warmup.sh          # 预克隆 .cache（可选）
├── src/
│   ├── app.py             # 应用入口 + APScheduler
│   ├── config.py          # 环境变量（DB 路径、刷新间隔）
│   ├── fetcher/           # 数据抓取层（lore, git）
│   ├── parser/            # 数据解析层（feed, commit）
│   ├── store/             # SQLite 存储层
│   └── api/               # FastAPI 路由、刷新管道、可选通知
├── static/
│   └── index.html         # 前端单页
└── tests/                 # 单元/集成测试
```

## 常见问题

**Q: lore.kernel.org 网页返回 `Anubis` 反爬虫页面？**
A: 本项目不走 HTTP，走 git 协议（`https://lore.kernel.org/linux-mm/0` 等 public-inbox 分片仓库），能绕过 Anubis。

**Q: kernel 源抓取失败？**
A: 克隆顺序包括 `git.kernel.org`（HTTPS）、GitHub、`git://git.kernel.org/...`（端口 9418）以及 `mirrors.edge.kernel.org` 等镜像。若仍失败，lore 数据仍可入库；可稍后再试或手动 Refresh。

**Q: 端口 8000 被占用？**
A: 指定别的端口：`uvicorn src.app:app --port 8001`

**Q: 想修改刷新间隔或数据库路径？**
A: 设置环境变量 `REFRESH_INTERVAL_MINUTES` 与 `TRACKER_DB_PATH`（见上文「环境变量」）。

## 清理

```bash
rm -f tracker.db         # 清空本地数据库
rm -rf .cache            # 清空克隆的 git 缓存（会强制下次重新克隆）
```

## 许可

本项目仅用于学习/演示 Linux 内核社区跟踪工具的实现。

# 项目进度

## 总览

| 指标 | 数值 |
|---|---|
| 源码行数 | **~737** / 2000（约 37%）|
| 测试行数 | （随迭代增长）|
| 测试用例 | **81 passed** |
| Git commit | （见 `git log`）|
| 运行状态 | ✅ 可本地部署，lore 数据稳定抓取 |

## 里程碑提交整理（按时间从旧到新）

下表对应 `git log` 中紧挨着的三个早期提交（`ba5b72a` → `5bed43f` → `ca3f70e`）；**当前**最新提交请以 `git log -3` 为准。

| Commit | 标题 | 说明 |
|---|---|---|
| `ba5b72a` | `v1` | 可工作的中间里程碑（抓取、解析、API、前端与定时任务已贯通）。 |
| `5bed43f` | `v1.1` | **lore 链接修复**：从 public-inbox 的 `m` blob 解析 **Message-ID**，拼出正确的 lore.kernel.org URL；`unique_id` 与解析管道同步调整。 |
| `ca3f70e` | `docs: add README, design, and progress documents` | 新增部署说明、架构设计（含 mermaid）、本进度文档；无业务逻辑变更。 |

> 建议后续新提交使用 **Conventional Commits** 风格（`feat:` / `fix:` / `docs:`），避免仅用 `v1.x` 作为唯一说明。

### 配置 — 环境变量 &nbsp;`506748a`

- `src/config.py`：`TRACKER_DB_PATH`、`REFRESH_INTERVAL_MINUTES`
- `app.py` / `routes.py` 共用同一套路径与间隔；新增 `tests/test_config.py`

### 功能扩展 — FTS 搜索、kernel 多镜像、通知、Docker &nbsp;`b54548c`

- `store/db.py`：独立 FTS5 表 + 触发器；`GET /api/activities?q=`；首页搜索框
- `fetcher/git.py`：`git://` 与 edge kernel HTTPS 镜像
- `api/notify.py`：`NOTIFY_WEBHOOK_URL`、可选 SMTP；`refresh` 管道在入库后触发
- `Dockerfile`、`docker-compose.yml`、`scripts/warmup.sh`；文档与测试同步

## 迭代历史

### 迭代 1 — 基础骨架 &nbsp;`66c30b6`

- 项目目录结构：`src/{fetcher,parser,store,api}`, `static/`, `tests/`
- `requirements.txt`（FastAPI + uvicorn + httpx + feedparser + apscheduler + pytest）
- `src/store/db.py`：`Activity` dataclass + SQLite CRUD（插入去重、过滤、分页、统计）
- 16 个 DB 测试全部通过

### 迭代 2 — 数据抓取层 &nbsp;`8741927`

- `src/fetcher/lore.py`：lore Atom feed 抓取（初版基于 httpx）
- `src/fetcher/git.py`：GitHub API commit 抓取（初版）
- 新增 13 个抓取测试（29 total）

### 迭代 3 — 数据解析层 &nbsp;`9309c04`

- `src/parser/feed.py`：Atom XML → Activity（使用 feedparser）
- `src/parser/commit.py`：GitHub JSON → Activity
- 新增 26 个解析测试（55 total）

### 迭代 4 — API 层 &nbsp;`a070898`

- `src/api/routes.py`：FastAPI 路由 `/api/activities`, `/api/stats`, `/api/refresh`
- `src/api/refresh.py`：数据管道 fetch → parse → store
- 新增 11 个 API/refresh 测试（66 total）

### 迭代 5 — Web 前端 + 定时任务 &nbsp;`3ba86f9`

- `src/app.py`：FastAPI + APScheduler，每 30 分钟自动刷新
- `static/index.html`：深色主题响应式 Web UI（活动列表、子系统/来源筛选、统计面板、分页）
- 端到端可启动

### 修复 — 切换到 git 协议 &nbsp;`092ebbd`

**问题**：初次启动抓取数据时 lore.kernel.org Atom feed 返回 404，GitHub API 返回 403（速率限制）。

**根因**：
- lore.kernel.org 全站部署了 **Anubis 反爬虫 JS challenge**，所有 HTTP 资源被拦截
- GitHub REST API 未认证时限速 60 req/h，不足以支持定期刷新

**方案**：放弃 HTTP API，改走 **git 协议**
- lore：`git clone --bare --depth` public-inbox 分片仓库（`linux-mm/0` 等）
- kernel：`git clone --bare --depth --filter=blob:none` torvalds/linux，配 GitHub 镜像 fallback

**健壮性加固**：
- lore shard 找不到最新时自顶向下回退
- `MAX_RETRIES=3`，指数退避
- `asyncio.wait_for` 超时（lore 60s、kernel 120s），防止 TLS 挂起
- 两个数据源相互独立，单源失败不阻塞另一源

**验证**：服务端启动后成功抓到 100 条 lore 活动，Web UI 正常渲染。

### 修复 — lore URL 使用 Message-ID &nbsp;`5bed43f`

**问题**：用户点击 UI 中的 lore 链接（形如 `https://lore.kernel.org/linux-cxl/<git-sha>/`）返回 "Message-ID not found"。

**根因**：之前用 public-inbox git 仓库里的 **commit SHA** 拼 URL，而 lore 的 URL 路径期望的是 **邮件的 Message-ID**（两者完全不同）。

**方案**：改为从 public-inbox 提交的 `m` blob 读取完整邮件头
- `git show <sha>:m` 拿前 4 KB 的邮件原文
- 解析 RFC 822 头，提取 `Message-ID`、`From`、`Subject`、`Date`
- `Message-ID` 去掉 `<>` 后直接拼到 URL，并作为数据库 `unique_id`
- RFC 2822 日期通过 `email.utils.parsedate_to_datetime` 转 ISO 8601

**接口变动**：`fetch_all_lore_logs` → `fetch_all_lore_messages`；返回类型 `list[str]` → `list[dict]`。Parser / refresh / 测试同步更新。

**验证**：
- 64 个测试全部通过
- Live 运行抓到 41 条 lore 活动，URL 形如 `https://lore.kernel.org/linux-cxl/aeG4UnyYd1FKdt1D@wunner.de/`，格式正确

## 规格约束进度

| 要求 | 当前 | 状态 |
|---|---|---|
| 代码 ≤ 2K 行（测试除外）| ~990 行 | ✅ |
| 函数 ≤ 50 行 | 最长 ~40 行 | ✅ |
| 每个函数和模块需测试 | 70 个测试覆盖含 `config` 等模块 | ✅ |
| 每次迭代通过用例并提交 | 每次变更跑通 `pytest` | ✅ |
| 分层解耦 | 6 层单向依赖 | ✅ |

## 已知限制 / 后续工作

- [x] kernel 多镜像：`git.py` 中 HTTPS / GitHub / `git://` / edge kernel mirror 顺序尝试。
- [x] 全文搜索：SQLite FTS5（`activities_fts` + 触发器），API `q=` 与首页搜索框。
- [x] 定时任务间隔与 DB 路径：`REFRESH_INTERVAL_MINUTES`、`TRACKER_DB_PATH`。
- [x] Docker（`Dockerfile` + `docker-compose.yml`）与 `scripts/warmup.sh` 预热缓存。
- [x] 推送：`NOTIFY_WEBHOOK_URL` 与可选 SMTP（`src/api/notify.py`）。

## 如何继续开发

见 [`README.md`](README.md)（部署使用）和 [`design.md`](design.md)（架构与扩展点）。

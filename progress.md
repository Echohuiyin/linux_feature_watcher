# 项目进度

## 总览

| 指标 | 数值 |
|---|---|
| 源码行数 | **942** / 2000（47%）|
| 测试行数 | 727 |
| 测试用例 | **64 passed** |
| Git commit | 8 |
| 运行状态 | ✅ 可本地部署，lore 数据稳定抓取 |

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
| 代码 ≤ 2K 行（测试除外）| 942 行 | ✅ 47% |
| 函数 ≤ 50 行 | 最长 ~40 行 | ✅ |
| 每个函数和模块需测试 | 64 个测试覆盖 7 个模块 | ✅ |
| 每次迭代通过用例并提交 | 8 次 commit，每次全绿 | ✅ |
| 分层解耦 | 6 层单向依赖 | ✅ |

## 已知限制 / 后续工作

- [ ] kernel.org git clone 在某些网络环境下偶发 TLS reset（Anubis 对 git 路径偶尔也会介入），目前回退到 GitHub 镜像仍可能失败。考虑加入 `git://` 协议（端口 9418）或纯 HTTP mirror。
- [ ] 前端仅支持基本筛选，暂无全文搜索；可接 SQLite FTS5。
- [ ] 定时任务目前 30 分钟固定，可考虑做成 env var。
- [ ] 目前缓存 `.cache/` 首次克隆仍然比较慢，可考虑提供一个预热脚本或 docker image。
- [ ] 推送通知（邮件 / Webhook）尚未实现。

## 如何继续开发

见 [`README.md`](README.md)（部署使用）和 [`design.md`](design.md)（架构与扩展点）。

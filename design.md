# 架构设计

## 1. 设计目标

源自 [`spec.md`](spec.md)：

- 实时获取 Linux 社区 **MM（内存管理）** 和 **CXL** 模块开发进展
- 代码 ≤ 2K 行（测试除外），函数 ≤ 50 行
- 每个模块/函数需测试
- 每次迭代通过全部用例，并 `git commit`
- 分层解耦

## 2. 数据源调研

| 源 | 适用 | 访问方式 | 备注 |
|---|---|---|---|
| **lore.kernel.org** | 最新 patch、讨论、RFC | **git 协议**（public-inbox 分片仓库） | 网页走 HTTP 会被 Anubis 反爬拦截 |
| **git.kernel.org** `torvalds/linux` | 已合入 commit | git clone | 可能因 TLS 波动失败，有 GitHub 镜像兜底 |
| ~~GitHub REST API~~ | - | - | **弃用**：60 请求/小时的速率限制 |
| ~~lore Atom feed~~ | - | - | **弃用**：HTTP 被 Anubis 挡住 |

### 2.1 lore.kernel.org 的 public-inbox 格式

- 每个邮件列表是若干"分片"git 仓库：`linux-mm/0`, `linux-mm/1`, ...
- 最新分片编号最大
- 每封邮件 = 一个 commit，commit tree 下有唯一的 blob `m`，内容为完整 RFC822 邮件
- 为构造正确的 lore URL 必须从邮件头取 **Message-ID**，不能用 git commit SHA

### 2.2 lore URL 格式

```
https://lore.kernel.org/linux-{mm|cxl}/{Message-ID}/
```

## 3. 分层架构

```mermaid
graph TD
    subgraph external [外部数据源]
        LoreRepos["lore public-inbox<br/>分片 git 仓库"]
        KernelRepo["torvalds/linux<br/>主线仓库"]
    end

    subgraph fetcher [Fetcher 层]
        LoreFetcher["src/fetcher/lore.py<br/>git clone + 邮件头抽取"]
        GitFetcher["src/fetcher/git.py<br/>git clone + git log"]
    end

    subgraph parser [Parser 层]
        FeedParser["src/parser/feed.py<br/>邮件 dict → Activity"]
        CommitParser["src/parser/commit.py<br/>log 行 → Activity"]
    end

    subgraph store [Store 层]
        DB[("SQLite<br/>tracker.db")]
    end

    subgraph api [API 层]
        Routes["src/api/routes.py<br/>FastAPI"]
        Refresh["src/api/refresh.py<br/>pipeline"]
    end

    subgraph app [应用层]
        App["src/app.py<br/>Uvicorn + APScheduler"]
    end

    subgraph web [Web 层]
        Static["static/index.html"]
    end

    LoreRepos --> LoreFetcher
    KernelRepo --> GitFetcher
    LoreFetcher --> FeedParser
    GitFetcher --> CommitParser
    FeedParser --> DB
    CommitParser --> DB
    Refresh --> LoreFetcher
    Refresh --> GitFetcher
    Refresh --> FeedParser
    Refresh --> CommitParser
    DB --> Routes
    Routes --> Static
    App --> Routes
    App --> Refresh
```

## 4. 模块职责

| 层 | 文件 | 职责 |
|---|---|---|
| Fetcher | `fetcher/lore.py` | 寻找最新 shard → clone/fetch → `git log` 拿 SHA → `git show <sha>:m` 读邮件头 → 返回 `[{message_id, from, subject, date}]` |
| Fetcher | `fetcher/git.py` | clone/fetch torvalds/linux（多镜像 fallback）→ `git log --all -- {path}` → 返回 `sha\|author\|title\|iso_date` 行 |
| Parser  | `parser/feed.py` | 邮件 dict → `Activity`（RFC2822 日期转 ISO8601，URL 用 Message-ID）|
| Parser  | `parser/commit.py` | log 行 → `Activity`（URL 用 kernel.org cgit）|
| Store   | `store/db.py` | `Activity` + SQLite CRUD、FTS5 全文检索（`activities_fts`） |
| API     | `api/routes.py` | FastAPI 路由：`/api/activities`、`/api/stats`、`/api/refresh` |
| API     | `api/refresh.py` | 编排 fetch → parse → insert，两个源独立，单源失败不影响另一源 |
| Config  | `config.py` | `TRACKER_DB_PATH`、刷新间隔、可选 Webhook/SMTP 等 |
| Notify  | `api/notify.py` | 刷新后对新条目发 Webhook / 邮件（可选） |
| App     | `app.py` | Lifespan 管理 + APScheduler（启动即刷一次，之后按配置间隔）|
| Web     | `static/index.html` | 单页原生 HTML/CSS/JS，无框架 |

## 5. 数据模型

`activities` 表（见 [`src/store/db.py`](src/store/db.py)）：

| 字段 | 类型 | 说明 |
|---|---|---|
| `id` | INTEGER PK | 自增主键 |
| `source` | TEXT | `"lore"` 或 `"git"` |
| `subsystem` | TEXT | `"mm"` 或 `"cxl"` |
| `title` | TEXT | 邮件 subject 或 commit 标题 |
| `author` | TEXT | 邮箱地址 / 作者名 |
| `date` | TEXT | ISO 8601 时间戳 |
| `url` | TEXT | 可点击跳转的原始链接 |
| `summary` | TEXT | 预留摘要字段 |
| `unique_id` | TEXT UNIQUE | Message-ID 或 commit SHA，用于去重 |

索引：`subsystem`, `source`, `date DESC`。

## 6. 关键设计决策

### 6.1 为什么走 git 协议，不走 HTTP API？

- lore 的 HTTP 网页被 Anubis 反爬保护，但 `git ls-remote`/`git clone` 仍可正常访问 public-inbox 分片仓库
- GitHub REST API 60 req/h 限制对定时刷新不够用
- git 协议天然支持增量 `fetch`，比反复重下 Atom feed 高效

### 6.2 为什么从邮件头提取 Message-ID？

初版用 commit SHA 拼 URL，点击后 lore 返回 **not found**。因为 lore 的 URL 路径是邮件的 Message-ID，而不是 public-inbox 仓库里对应邮件的 commit SHA。我们读取每封邮件的 `m` blob，解析 RFC822 头，取出 `Message-ID` 并剥掉 `<>`。

### 6.3 健壮性机制

| 风险 | 缓解 |
|---|---|
| lore 分片不可达 | shard 自顶向下回退（最新找不到就试低一号）|
| 网络抖动 / TLS 重置 | `MAX_RETRIES=3`，指数退避 |
| git 进程挂起 | `asyncio.wait_for` 强制超时（lore 60s，kernel 120s）|
| 单源失败 | 两路 `_refresh_lore` / `_refresh_kernel` 各自 try/except，互不阻塞 |
| 重复入库 | `unique_id UNIQUE` 约束 + `INSERT ... IntegrityError` 捕获 |

### 6.4 分层解耦

- Fetcher 层只输出"原始格式"（字符串/字典），不依赖数据库
- Parser 层只把原始格式转成 `Activity` 对象，不做 I/O
- Store 层只管 SQLite，不知道数据从哪来
- 任何一层替换都不影响其它层

## 7. 运行时数据流

```mermaid
sequenceDiagram
    participant S as APScheduler
    participant R as refresh_all
    participant L as LoreFetcher
    participant K as KernelFetcher
    participant P as Parsers
    participant D as SQLite
    participant U as Web UI

    S->>R: 每 30min 触发
    par lore
        R->>L: fetch_all_lore_messages()
        L->>L: git ls-remote(找最新分片)
        L->>L: git clone/fetch 浅克隆
        L->>L: git log 拿 SHA 列表
        L->>L: git show <sha>:m 抽邮件头
        L-->>R: [{message_id, from, subject, date}]
    and kernel
        R->>K: fetch_all_kernel_logs()
        K->>K: git clone/fetch(多镜像 fallback)
        K->>K: git log --all -- mm/, drivers/cxl/
        K-->>R: [sha|author|title|date]
    end
    R->>P: parse_*
    P-->>R: [Activity]
    R->>D: insert_many(去重)
    D-->>R: 新增条数
    U->>D: GET /api/activities
    D-->>U: JSON
```

## 8. 规格约束对照

| 规格 | 实现 |
|---|---|
| 代码 ≤ 2K 行 | 源码 **942 行** ✓ |
| 每个函数和模块需测试 | 每层 1-2 个测试文件，共 **64 个测试** ✓ |
| 每次迭代需通过所有用例并 git commit | 6 次 commit，每次全部通过 ✓ |
| 分层解耦 | fetcher / parser / store / api / app / web 六层严格单向依赖 ✓ |
| 函数 ≤ 50 行 | 最长函数 ~40 行 ✓ |

## 9. 可扩展方向

- 增加子系统：只需往 `LORE_REPOS` 和 `SUBSYSTEM_PATHS` 加映射
- 增加数据源：实现一个新的 Fetcher + Parser，`refresh_all` 里加一路
- 推送通知：在 `_refresh_*` 里新条目入库后触发 Webhook
- 全文搜索：把 `title + summary` 入 SQLite FTS5 索引

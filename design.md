# 架构设计

目标与约束见 [`spec.md`](spec.md)。本文描述**当前实现**的数据源、分层与数据流。

## 1. 数据源

| 源 | 方式 | 说明 |
|---|---|---|
| lore（mm / cxl 列表） | `git` 克隆 public-inbox 分片 | HTTP/Atom 被 Anubis 拦截，故不用 REST/网页 |
| torvalds/linux | `git` 浅克隆 + `git log -- path` | 多镜像：HTTPS、GitHub、`git://`、edge kernel |

lore 每封邮件对应一个 commit，树中 blob `m` 为 RFC822 正文；**URL 必须用邮件头 `Message-ID`**，不能用 git commit SHA。

## 2. 分层与职责

```
fetcher → parser → store ← api (routes + refresh + notify)
                ↑
         app (scheduler + static)
```

| 模块 | 职责 |
|---|---|
| `fetcher/lore.py` | 选 shard → clone/fetch → `git show :m` 抽头 → `message_id` 等 |
| `fetcher/git.py` | 多镜像 clone/fetch → `git log` 行 |
| `parser/feed.py` / `commit.py` | 原始数据 → `Activity` |
| `store/db.py` | SQLite、`activities`、FTS5 `activities_fts`（触发器）、去重 |
| `api/routes.py` | REST；`q` 走 FTS |
| `api/refresh.py` | 编排抓取与入库；聚合新行 |
| `api/notify.py` | 可选 Webhook / SMTP |
| `config.py` | 环境变量 |
| `app.py` | 生命周期、定时刷新、静态页 |

## 3. 数据模型（`activities`）

| 字段 | 说明 |
|---|---|
| `source` | `lore` / `git` |
| `subsystem` | `mm` / `cxl` |
| `unique_id` | Message-ID 或 commit SHA，唯一去重 |
| `title` `author` `date` `url` `summary` | 展示与 FTS 索引字段 |

## 4. 数据流（简）

定时或手动 `refresh_all` → lore / kernel 并行抓取 → 解析 → `insert_many` → 若有新行且配置了通知则 Webhook/邮件 → UI 经 `/api/*` 读库。

## 5. 健壮性要点

- 分片与镜像失败：回退 / 换 URL；单源异常不阻塞另一源  
- 超时：`asyncio.wait_for`（lore / kernel 分别设限）  
- 去重：`unique_id` 唯一约束  

## 6. 规格对照（当前）

| 项 | 状态 |
|---|---|
| 源码 ≤ 2K 行（测试除外） | ~990 行 |
| 测试 | `pytest tests/` 全绿 |
| 分层与函数长度 | 符合 `spec.md` |

扩展子系统：增加 `LORE_REPOS` / `SUBSYSTEM_PATHS` 与 refresh 中的一路即可。

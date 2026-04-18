# 架构设计（小白版）

这套系统可以理解成 5 层：

1. **fetcher**：从 lore / kernel 抓原始数据  
2. **parser**：把原始数据转成统一 `Activity`  
3. **store**：SQLite（活动 FTS + 议题/订阅相关表）  
4. **api**：提供 `/api/*` 接口  
5. **app/web**：定时任务 + 静态页面展示  

## 数据从哪里来

- **lore**：public-inbox 的 git 分片仓库  
- **kernel**：`torvalds/linux`，多镜像回退  

重点：lore 链接必须用 **Message-ID**，不能用 commit SHA。

## 一次刷新做了什么

`refresh_all` 会：

1. 抓 lore 与 kernel 日志  
2. 解析成 `Activity`，按 `unique_id` 去重入库  
3. 从 lore 线程 / git 提交管线 **ingest** 到 `threads`、`series`、`topics`、`topic_events`，并更新评分与摘要字段  
4. 若有**新活动**，按配置发 Webhook / 邮件  
5. 若有**议题变更**，按订阅规则与热度阈值发 **议题相关** 通知（可与活动通知并行）  

## 关键表

**活动**

- `activities`：`source`（`lore`|`git`）、`subsystem`（`mm`|`cxl`）、`unique_id`、展示字段等  
- `activities_fts`：全文检索  

**议题（从 lore 线程与 git 系列推导）**

- `threads`、`series`：线程与补丁系列元数据  
- `topics`：对外展示的议题行（热度/争议/进展分、摘要、`event_count` 等）  
- `topic_events`：议题与 `activities` 的关联事件  

**订阅**

- `subscriptions`：筛选条件、渠道（如 webhook）、节奏等  
- `digests`：按订阅生成的摘要记录  

## 规格对照

- 源码 ≤ 2000 行（测试不计）：当前 `src/` 约 1750 行（以仓库内 `wc` 为准），满足  
- 函数 ≤ 50 行：满足  
- 分层解耦：满足  
- 测试覆盖各模块：满足  

细节以 `spec.md`、`progress.md` 为准。

# 架构设计（小白版）

这套系统可以理解成 5 层：

1. **fetcher**：从 lore / kernel 抓原始数据
2. **parser**：把原始数据转成统一 `Activity`
3. **store**：写入 SQLite，并提供 FTS 搜索
4. **api**：提供 `/api/*` 接口
5. **app/web**：定时任务 + 页面展示

## 数据从哪里来

- lore：public-inbox 的 git 分片仓库
- kernel：`torvalds/linux`，多镜像回退

重点：lore 链接必须用 **Message-ID**，不能用 commit SHA。

## 一次刷新做了什么

`refresh_all` 会：
1. 抓 lore 和 kernel
2. 解析成 `Activity`
3. 去重入库（`unique_id`）
4. 若有新数据，按配置发 Webhook/邮件通知

## 关键表

`activities`：
- `source`：`lore` / `git`
- `subsystem`：`mm` / `cxl`
- `unique_id`：唯一键（用于去重）
- `title/author/date/url/summary`：展示字段

并有 `activities_fts` 用于全文检索。

## 规格对照

- 源码 < 2000 行：满足
- 函数 <= 50 行：满足
- 分层解耦：满足
- 测试覆盖各层：满足

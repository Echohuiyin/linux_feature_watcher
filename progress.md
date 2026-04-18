# 项目进度（简版）

## 当前状态

- 核心功能：已完成（活动流 + 议题 + 订阅/摘要 + 通知）
- 测试：`pytest tests/` 全绿
- 部署：支持 `./scripts/deploy.sh`（需 **Compose v2**：`docker compose`）

## 已实现功能

- lore + kernel 双源抓取；Message-ID 正确生成 lore 链接  
- SQLite 入库、去重、FTS 搜索  
- 议题：`threads` / `series` / `topics` / `topic_events`，评分与规则摘要；`hot` / `changed` 等接口  
- Web：Activities / Topics 视图、筛选、搜索、分页  
- 定时刷新 + 手动刷新  
- 订阅配置、digest 生成与存储  
- 可选 Webhook / SMTP（新活动 + 议题告警等，见 `src/api/notify.py`）  
- Docker 与数据卷（`tracker-data`、`tracker-cache`）  

## 规格检查（spec.md）

- [x] 源码 ≤ 2000 行（测试不计）  
- [x] 每个函数与模块有测试  
- [x] 每次迭代通过用例并提交版本控制  
- [x] 分层解耦；单函数 ≤ 50 行  
- [x] 文档保持小白风格、简要明了  

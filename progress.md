# 项目进度（简版）

## 当前状态

- 核心功能：已完成
- 测试：`pytest tests/` 全绿
- 部署：支持 `./scripts/deploy.sh`

## 已实现功能

- lore + kernel 双源抓取
- Message-ID 正确生成 lore 链接
- SQLite 入库 + 去重 + FTS 搜索
- Web 页面筛选/搜索/分页
- 定时刷新 + 手动刷新
- 可选 Webhook/SMTP 通知
- Docker 与缓存预热脚本

## 规格检查（spec.md）

- [x] 源码 <= 2000 行
- [x] 每个模块有测试
- [x] 每次迭代通过用例并提交
- [x] 分层解耦、函数 <= 50 行
- [x] 文档小白风格、简要明了

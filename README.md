# Kernel Tracker

一个小工具：追踪 Linux **MM/CXL** 开发动态；支持按 **活动（Activity）** 与 **议题（Topic）** 浏览，并可配置 **订阅** 与通知。

## 1 分钟上手（推荐）

前提：已安装 **Docker** 与 **Compose v2**（命令为 `docker compose`，不要用已废弃的 `docker-compose` v1；在 Docker 29+ 上会报错 `ContainerConfig`）。

Ubuntu 22.04 示例：

```bash
sudo apt-get update && sudo apt-get install -y docker-compose-v2
docker compose version
```

```bash
./scripts/deploy.sh
```

启动后打开：`http://localhost:8000`

- 页顶可在 **Activities** / **Topics** 两种视图间切换；支持子系统（mm/cxl）、来源（lore/git）筛选与标题/作者搜索。
- 首次启动会拉取数据，通常 1–3 分钟。
- 数据库存放在 Docker 卷 `tracker-data`；git 缓存在 `tracker-cache`。

若当前终端无权访问 Docker，可先执行 `newgrp docker` 或重新登录后再运行脚本。

## 本地运行（不用 Docker）

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn src.app:app --host 0.0.0.0 --port 8000
```

测试：

```bash
python3 -m pytest tests/ -q
```

## 常用 API

**活动**

- `GET /api/activities`：列表；查询参数 `q`（全文）、`subsystem`（`mm`|`cxl`）、`source`（`lore`|`git`）、`limit`、`offset`。
- `GET /api/stats`：统计。
- `POST /api/refresh`：手动拉取并入库，返回 `inserted` 条数。

**议题**

- `GET /api/topics`：议题列表；可选 `subsystem`、`status`、`q`（标题/摘要模糊）、`limit`、`offset`。
- `GET /api/topics/hot`：按热度等排序的热门议题，`limit`。
- `GET /api/topics/changed`：自某时刻起有变化的议题，必填 `since`（时间字符串），`limit`。
- `GET /api/topics/{topic_id}`：单个议题详情。

**订阅**

- `GET /api/subscriptions`：订阅列表。
- `POST /api/subscriptions`：创建订阅（见下文「订阅怎么用」）。
- `POST /api/subscriptions/{sub_id}/digest`：手动生成并保存一段摘要（测试用）；`hours` 为回溯小时数。

交互式文档：`http://localhost:8000/docs`

## 常用环境变量

| 变量 | 含义 |
|------|------|
| `TRACKER_DB_PATH` | SQLite 路径（默认 `tracker.db`） |
| `REFRESH_INTERVAL_MINUTES` | 定时刷新间隔（分钟，默认 `30`） |
| `NOTIFY_WEBHOOK_URL` | 可选；有新活动时 POST JSON |
| `NOTIFY_SMTP_HOST` / `NOTIFY_SMTP_PORT` / `NOTIFY_SMTP_USER` / `NOTIFY_SMTP_PASSWORD` | 可选；发邮件需同时配置 `NOTIFY_MAIL_FROM`、`NOTIFY_MAIL_TO` |
| `TOPIC_ALERT_HEAT_THRESHOLD` | 议题热度告警阈值（默认 `12`） |
| `DIGEST_DEFAULT_HOURS` |  digest 相关默认窗口（小时，默认 `168` 即一周） |
| `KERNEL_GIT_MIRRORS` | 可选；**覆盖**内置列表的 `torvalds/linux` 克隆地址，英文逗号分隔，按顺序尝试（见下文「国内镜像」） |

完整定义见 `src/config.py`。Docker 部署时可在 `docker-compose.yml` 的 `environment` 中覆盖。

### 国内镜像（内核 `linux.git`）

访问 `git.kernel.org` / GitHub 不稳定时，可只配 **内核仓库** 镜像（**不影响** lore 邮件列表，lore 仍从 `lore.kernel.org` 的 git 拉取；若 lore 也慢，需自行配置 **系统级** `git` 代理或网络）。

示例（清华镜像优先，官方与 GitHub 作后备，请按需增删）：

```bash
export KERNEL_GIT_MIRRORS="https://mirrors.tuna.tsinghua.edu.cn/git/linux.git,https://mirrors.ustc.edu.cn/git/linux.git,https://github.com/torvalds/linux.git"
```

修改后需 **重建/重启** 服务；若已有失败过的本地克隆，可删掉 Docker 卷 `tracker-cache` 后再启动，以重新从镜像克隆。

## 订阅怎么用

订阅针对 **议题（topics）** 的筛选结果做推送，不是「订阅邮件列表」本身。

1. **先配通知通道（至少一种）**  
   - Webhook：设置环境变量 `NOTIFY_WEBHOOK_URL`（全局新活动、高热议题、以及订阅里 `channel=webhook` 且未单独填 `target` 时）。  
   - 邮件：配置 `NOTIFY_SMTP_*` 与 `NOTIFY_MAIL_FROM` / `NOTIFY_MAIL_TO`。  
   - 某条订阅可单独指定 `target`（webhook URL 或收件邮箱），见下。

2. **创建一条订阅**（`POST /api/subscriptions`，JSON 示例）：

```json
{
  "name": "mm 高热",
  "subsystem": "mm",
  "keyword": "CXL",
  "min_heat": 5,
  "min_controversy": 0,
  "min_progress": 0,
  "channel": "webhook",
  "target": "https://example.com/your-hook",
  "cadence": "realtime",
  "is_enabled": 1
}
```

- `subsystem`：空表示不限；`mm` / `cxl` 表示只关心该子系统。  
- `keyword`：可选；非空时要求议题的 **title 或 summary** 里包含该子串（不区分大小写）。  
- `min_heat` / `min_controversy` / `min_progress`：议题评分下限，满足才命中。  
- `channel`：`webhook` 或 `email`。  
- `target`：若为空，webhook 用 `NOTIFY_WEBHOOK_URL`，邮件依赖全局 SMTP 与 `NOTIFY_MAIL_TO`（具体见 `src/api/notify.py`）。  
- `cadence`：  
  - **`realtime`**：每次刷新后，若本轮有议题变更且命中该订阅，会推送（webhook/email）。  
  - **`daily` / `weekly`**：在刷新流程里生成 digest 摘要并尝试发送（需 SMTP 或 webhook 有效）。

3. **与全局告警的区别**  
   - 新活动、全局 `NOTIFY_WEBHOOK_URL`：见环境变量说明。  
   - 议题热度超过 `TOPIC_ALERT_HEAT_THRESHOLD`（默认 12）会额外发「高热议题」类通知（不依赖订阅表）。

4. **手动试摘要**  
   - `POST /api/subscriptions/{id}/digest?hours=168` 可生成并落库一段 digest，便于检查内容是否符合预期。

## 常见问题

- **Topics 为空、或只有 lore 没有 git**  
  - 议题是在 **刷新** 时从已入库的活动推导的；每次刷新结束会 **自动回填** 尚未关联议题的旧活动（避免历史库永远没有议题）。  
  - **git 来源**：依赖容器内能访问外网克隆 `torvalds/linux`（首次较慢）。若增量 **`git fetch` 失败**（网络抖动、浅克隆限制等），新版本会 **仍使用本地已有克隆** 跑 `git log`，不再整段跳过 kernel 数据；请更新镜像后重试 `POST /api/refresh`。  
  - 若 `GET /api/stats` 里 `mm_git` / `cxl_git` 仍为 0，看日志是否仍有 `Kernel git refresh failed`（例如首次 **clone** 也失败，需检查网络/DNS）。  
  - **筛选**：页面上若选了 **source = git**，而库里尚未成功写入 git 活动，列表会为空；先清掉「来源」筛选或看 **All** 与统计。

- `docker: not found`：先安装 Docker Desktop/Engine。
- `permission denied`（连接 `docker.sock`）：将用户加入 `docker` 组后**重新登录**或 `newgrp docker`。
- `KeyError: 'ContainerConfig'`：说明在用旧版 `docker-compose` v1，请安装 Compose v2（见上文），只用 `docker compose`。
- lore 网页 403：正常，程序使用 git 抓取，不依赖网页。

## 其他文档

- `spec.md`：目标与工程约束（行数、测试、文档风格等）。
- `design.md`：架构与数据表说明。
- `progress.md`：功能清单与约束对照。

# Feedback Intelligence 技术手册与历史开发记录

以下为历史阶段记录。启动命令从发布副本根目录执行。实验数字仅描述各节所列批次和样本。

面向 AI 软件产品经理的用户反馈分析平台。Stage 1 完成「数据接入与管理」：把 Cherry Studio 的真实 GitHub Issues 以 CSV 形式导入，提供统一的总览、检索、筛选、详情与导入批次追溯能力；Stage 2 完成单条 / 批量 AI 分析与人工审核；Stage 3 完成基于问题单元的跨 Issue 聚类候选、重复检测与人工合并 / 拆分；Stage 3.5 把模型配置从环境变量升级为可在网页直接保存的 DeepSeek / OpenAI 兼容配置（Windows DPAPI 加密、动态生效、无需重启）；Stage 3.6–3.8 完成真实 DeepSeek 实验与质量复验；Stage 3.9 建立独立于 AI 结果的人工评测工作台（评测样本、人工结论、审核历史、仅统计已确认样本）；Stage 3.10 增加「规则 + LLM-as-a-Judge」自动评测，按分析逐条给出八维结论并与人工评测分开存储；Stage 3.11 对自动评测做可信度校准：版本能力注册表、历史子类型归一化、not_evaluable 与 uncertain/incorrect 区分、证据三指标与确定性总体聚合，全部通过离线重放完成，不调用模型。Stage 3.11-D 补齐校准批次生命周期（历史批次标记为被后续批次替代、同版本强制重建不再转移结果）与「多个核心维度部分正确」复核规则。

> **当前数据状态**：真实 300 条 Cherry Studio Issues 已于 2026-12-04 通过 CSV 导入（批次 #54，300 成功 / 0 跳过 / 0 失败），并已修复导入器字段别名导致的正文、作者、评论数、时间为空的问题（`scripts/repair_feedback_fields.py`）。
> 测试数据（`e2e` / `950xxx` / `96xxxx` 编号）始终在测试前后清理，不计入真实统计。当前模型服务处于 Mock 模式；网页保存的 DeepSeek 配置会优先于环境变量并立即生效。

## 目录

- [技术栈](#技术栈)
- [目录结构](#目录结构)
- [快速启动](#快速启动)
- [环境变量](#环境变量)
- [CSV 字段说明](#csv-字段说明)
- [测试](#测试)
- [页面截图](#页面截图)
- [文档索引](#文档索引)
- [Stage 3 范围与边界](#stage-3-范围与边界)
- [Stage 2 范围与边界](#stage-2-范围与边界)
- [Stage 1 范围与边界](#stage-1-范围与边界)

## 技术栈

| 层 | 选型 | 版本 |
| --- | --- | --- |
| 前端 | Next.js App Router + React + TypeScript | Next 15.5.x / React 19.0 |
| 样式 | Tailwind CSS | 3.4 |
| 后端 | Python + FastAPI + SQLAlchemy 2 + Alembic | Python 3.11.9 / FastAPI 0.115 |
| 数据库 | PostgreSQL（Docker 独立实例） | 16-alpine |
| 数据处理 | pandas + Python csv | pandas 2.2.3 |
| 问题聚类 | 纯 Python TF-IDF + 字符 n-gram + 余弦相似度 | 无额外依赖 |
| 测试 | pytest / vitest / Playwright | 8.3 / 2.1 / 1.65 |

服务端口（已避开本机既有占用，3102 与 8003 被其他程序占用）：

| 服务 | 地址 |
| --- | --- |
| 前端 | http://127.0.0.1:3202 |
| 后端 API | http://127.0.0.1:8103/api |
| Swagger 文档 | http://127.0.0.1:8103/api/docs |
| 发布副本 PostgreSQL | 127.0.0.1:5435 |

## 目录结构

```
feedback-intelligence-release/
├── backend/                     # FastAPI 服务
│   ├── app/
│   │   ├── api/                 # 路由：health / stats / feedback / imports / ai / analysis
│   │   ├── llm/                 # 模型适配层：Provider 接口 / OpenAI 兼容实现 / Mock / Schema / Prompt
│   │   ├── services/
│   │   │   ├── csv_import.py    # CSV 解析、校验、去重、预览与入库
│   │   │   └── analysis.py      # 分析编排、JSON 解析、证据校验、审核记录
│   │   ├── config.py            # pydantic-settings 配置
│   │   ├── db.py                # SQLAlchemy engine / session
│   │   ├── errors.py            # 统一错误响应
│   │   ├── models.py            # ORM 模型
│   │   ├── schemas.py           # Pydantic 响应模型
│   │   └── main.py              # 应用入口、CORS、异常处理
│   ├── alembic/                 # 数据库迁移（0001_initial → 0002_stage2_analysis）
│   ├── scripts/                 # 清理测试数据 / Stage 2 冒烟脚本
│   ├── tests/                   # pytest（84 个用例）
│   ├── requirements.txt
│   └── .env.example
├── frontend/                    # Next.js 管理后台
│   ├── app/
│   │   ├── (dashboard)/         # 总览 / 反馈列表 / 反馈详情 / AI 分析详情 / 导入 / 设置
│   │   ├── layout.tsx           # 全局布局
│   │   └── not-found.tsx        # 404
│   ├── components/              # 侧边栏、导入向导、筛选器、分页、AI 分析面板、审核面板
│   ├── lib/                     # API 客户端、格式化、分析格式化、类型、单元测试
│   ├── e2e/                     # Playwright 端到端测试 + fixture
│   ├── scripts/                 # 截图脚本（Stage 1 / Stage 2）
│   └── .env.example
├── deploy/docker-compose.yml    # 独立 PostgreSQL（独立容器/网络/数据卷）
├── samples/demo-feedback-3-rows.csv  # 演示用 3 行 CSV（非真实数据）
└── docs/                        # 架构、数据库、API、测试、验收文档
```

## 快速启动

前置：Docker Desktop 已运行、Node.js ≥ 18、Python 3.11。

**1. 启动并核对发布副本 PostgreSQL**

以下命令在发布副本根目录的 PowerShell 中执行。Compose 项目为 `feedback-intelligence-release`，容器、卷和网络分别为 `feedback-intelligence-release-postgres`、`feedback-intelligence-release-pgdata` 和 `feedback-intelligence-release-net`。实例仅监听 `127.0.0.1:5435`，PostgreSQL 集群标识为 `feedback_intelligence_release`。

| 用途 | 数据库名 | 生命周期 |
| --- | --- | --- |
| 开发 | `feedback_intelligence_release_dev` | 初始化卷时创建，保留本地导入记录。 |
| pytest | `feedback_intelligence_release_pytest` | 每次全量测试前，由夹具校验实例后重建。 |
| Playwright E2E | `feedback_intelligence_release_e2e` | 初始化卷时创建，按此库名迁移；E2E 初始化只清理该库的测试数据。 |


```bash
docker compose -f deploy/docker-compose.yml up -d
docker compose -f deploy/docker-compose.yml ps   # 等待 healthy
docker compose -f deploy/docker-compose.yml port postgres 5432   # 127.0.0.1:5435
docker compose -f deploy/docker-compose.yml exec postgres psql -U feedback -d feedback_intelligence_release_dev -Atc "SELECT current_setting('cluster_name'), current_database()"
# 预期 feedback_intelligence_release|feedback_intelligence_release_dev
```

**2. 启动后端**

```bash
cd backend
py -3.11 -m venv .venv                                  # 首次
.venv\Scripts\python -m pip install -r requirements.txt  # 首次
if (!(Test-Path .env)) { Copy-Item .env.example .env }
# 当前终端明确选用发布开发库；迁移入口会再次校验 URL、集群和实际库名。
$env:DATABASE_URL = 'postgresql+psycopg2://feedback:feedback_local_dev@127.0.0.1:5435/feedback_intelligence_release_dev'
.venv\Scripts\python -m alembic upgrade head
.venv\Scripts\python -m uvicorn app.main:app --host 127.0.0.1 --port 8103
```

**3. 启动前端**

```bash
cd frontend
npm install        # 首次
npm run dev        # 开发模式 http://127.0.0.1:3202
# 或生产模式：npm run build && npm run start
```

浏览器打开 http://127.0.0.1:3202 。

**可选：AI 模型配置**

```bash
# 方式一：接入真实 OpenAI 兼容服务（在 backend/.env 中设置，不要提交）
# LLM_PROVIDER=openai_compat
# LLM_BASE_URL=https://api.openai.com/v1
# LLM_API_KEY=<本地提供的密钥>
# LLM_MODEL=gpt-4o-mini

# 方式二：无密钥时使用 Mock 模式跑通全流程（仅用于开发与演示）
LLM_PROVIDER=mock .venv\\Scripts\\python -m uvicorn app.main:app --host 127.0.0.1 --port 8103
```

未配置密钥时界面会显示「未配置模型服务」，AI 分析接口返回 `llm_not_configured`；Mock 模式下分析结果会明确标注为模拟数据。

**4. 停止 / 重置**

```bash
# 停止服务：Ctrl+C
docker compose -f deploy/docker-compose.yml stop      # 停止数据库（保留数据）
docker compose -f deploy/docker-compose.yml down      # 移除容器，保留数据卷
```

> 不要执行 `docker volume prune` / `docker system prune`，会波及其他项目的数据卷。

## 环境变量

后端 `backend/.env`（模板见 [backend/.env.example](../backend/.env.example)）：

| 变量 | 默认值 | 说明 |
| --- | --- | --- |
| `DATABASE_URL` | `见后端环境变量模板中的本地开发连接串` | 独立数据库连接串 |
| `CORS_ORIGINS` | `http://127.0.0.1:3202,http://localhost:3202` | 允许的前端来源 |
| `STAGING_DIR` | `.staging` | 预览阶段 CSV 暂存目录 |
| `STAGING_TTL_MINUTES` | `120` | 预览有效期 |
| `MAX_UPLOAD_BYTES` | `20971520` | 上传大小上限（20MB） |
| `PREVIEW_ROW_LIMIT` | `20` | 预览返回行数 |
| `MAX_BODY_CHARS` | `200000` | 正文入库上限（超出截断并告警） |
| `DEFAULT_SOURCE_NAME` | `Cherry Studio` | 默认来源名称 |
| `LLM_PROVIDER` | `openai_compat` | `openai_compat` 或 `mock`（离线演示）；网页保存的配置优先级高于本组环境变量 |
| `LLM_BASE_URL` | `https://api.openai.com/v1` | OpenAI 兼容接口地址 |
| `LLM_API_KEY` | 空 | 模型密钥；为空时前端显示未配置，接口返回 `llm_not_configured` |
| `LLM_MODEL` | `gpt-4o-mini` | 模型名称 |
| `LLM_TIMEOUT_SECONDS` | `60` | 单次请求超时（秒） |
| `LLM_MAX_RETRIES` | `2` | 超时 / 429 / 5xx 的最大重试次数 |
| `LLM_MAX_TOKENS` | `8000` | 单次输出上限 |
| `LLM_TEMPERATURE` | `0.1` | 采样温度 |
| `LLM_JSON_MODE` | `true` | 是否请求 JSON 输出模式 |
| `ANALYSIS_BATCH_LIMIT` | `20` | 单次批量分析上限 |
| `PROMPT_VERSION` | `stage2-v1` | Prompt 版本号，写入分析记录 |

前端 `frontend/.env.local`（模板见 [frontend/.env.example](../frontend/.env.example)）：

| 变量 | 默认值 | 说明 |
| --- | --- | --- |
| `API_INTERNAL_URL` | `http://127.0.0.1:8103` | Next.js 服务端请求后端的地址 |

仓库不包含任何真实密钥；`.env`、`.env.local` 均被 `.gitignore` 忽略。

## CSV 字段说明

导入器支持中英文表头与常见别名，必需字段只有 **Issue 编号** 与 **标题**：

| 字段 | 识别别名（示例） | 必填 | 处理规则 |
| --- | --- | --- | --- |
| Issue 编号 | `Issue编号`、`issue_number`、`Number`、`编号` | ✅ | `#123`、`123.0` 均可；纯数字化 |
| 标题 | `标题`、`Title` | ✅ | 去首尾空白 |
| 正文 | `正文`、`Body`、`body_original`、`内容` | | 空正文允许；超长截断并告警，原文保存在 `raw_payload` |
| 状态 | `状态`、`State` | | open/opened/开启 → open；closed/已关闭 → closed；其他 → unknown |
| 作者 | `作者`、`Author`、`author_login`、`User` | | |
| 标签 | `标签`、`Labels`、`Tags` | | 支持 `,` `，` `;` `；` `\|` `、` 分隔或 JSON 数组；空标签 → `[]` |
| 评论数 | `评论数`、`Comments`、`comments_count`、`CommentCount` | | 空值 / 非数字 → 0 |
| 创建时间 | `创建时间`、`Created`、`CreatedAt`、`created_at_utc` | | ISO、`YYYY-MM-DD`、`YYYY/MM/DD HH:mm`、Unix 时间戳、Excel 序列号 |
| 更新时间 | `更新时间`、`Updated`、`UpdatedAt`、`updated_at_utc` | | 缺失时回退为创建时间 |
| 链接 | `链接`、`URL`、`Link` | | 非 http(s) 链接记录告警并使用 GitHub 默认链接 |
| 仓库 | `仓库`、`Repository` | | 默认 `CherryHQ/cherry-studio` |
| 来源 | `来源`、`Source` | | 默认取导入时填写的来源名称 |

编码支持：UTF-8 / UTF-8 BOM / UTF-16 / GB18030；分隔符自动识别 `,` `\t` `;`。

Cherry Studio 原始导出使用的 `body_original` / `author_login` / `comments_count` / `created_at_utc` / `updated_at_utc` 表头已纳入别名映射。若历史批次因旧版本导入器缺少别名而出现正文/作者/评论数/时间为空，可执行只补空、不覆盖的修复脚本：

```bash
cd backend
.venv/Scripts/python.exe scripts/repair_feedback_fields.py          # 预演
.venv/Scripts/python.exe scripts/repair_feedback_fields.py --apply  # 执行
```

脚本只读取该行已保存的 `raw_payload`（原始 CSV 行），仅在目标列为空时补齐，重复执行结果一致。

**去重规则**：`issue_key = github_issue:{编号}` 全局唯一。预览阶段标出「数据库已存在」与「文件内重复」，正式导入时按行跳过重复，因此重复导入不会产生重复记录。

**事务一致性**：正式导入在一个事务内完成「写入反馈 + 写批次 + 回填批次统计」，任何一行异常不会留下半批数据；预览文件带校验和，提交时校验，防止预览与提交内容不一致。

## 测试

以下命令从发布副本根目录执行。测试端口 8103 和 3202 应由本次 E2E 独占。若目标地址、集群或库名检查失败，停止执行并核对配置。

```powershell
# pytest 夹具只接受发布 pytest 库，管理员连接由同一 URL 派生。
$env:PYTEST_DATABASE_URL = 'postgresql+psycopg2://feedback:feedback_local_dev@127.0.0.1:5435/feedback_intelligence_release_pytest'
Push-Location backend
.venv/Scripts/python -m pytest -q
Pop-Location
```

E2E 后端终端执行以下命令。Alembic 在同一个连接上检查集群标识与实际库名后才运行迁移。

```powershell
cd backend
$env:DATABASE_URL = 'postgresql+psycopg2://feedback:feedback_local_dev@127.0.0.1:5435/feedback_intelligence_release_e2e'
$env:LLM_PROVIDER = 'mock'
$env:AUTO_EVAL_MOCK_JUDGE = 'true'
.venv/Scripts/python -m alembic upgrade head
.venv/Scripts/python -m uvicorn app.main:app --host 127.0.0.1 --port 8103
```

在第二个终端从 `frontend` 运行 `npm run build` 和 `npm run start`。在第三个终端从 `frontend` 运行下列命令。Playwright 校验后端健康接口中的集群与库名；清理脚本还会独立验证自己的连接。

```powershell
$env:E2E_DATABASE_URL = 'postgresql+psycopg2://feedback:feedback_local_dev@127.0.0.1:5435/feedback_intelligence_release_e2e'
npm test
npx tsc --noEmit
npx playwright test
```

以下为历史阶段截图脚本，路径相对于 `frontend`。

```bash
# 重新生成验收截图
node scripts/screenshots.mjs
node scripts/screenshots-stage2.mjs
node scripts/screenshots-stage3.mjs
node scripts/screenshots-stage3.5.mjs
node scripts/screenshots-stage3.6.mjs
node scripts/screenshots-stage3.7.mjs
node scripts/screenshots-stage3.8.mjs
node scripts/screenshots-stage3.9.mjs
```

详细结果与覆盖矩阵见 [测试报告](test-report.md)。

## 页面截图

发布副本的合成数据截图见[作品集首页](../README.md)。真实数据截图仅保存在原项目。

## 文档索引

- [技术架构说明](architecture.md)
- [数据库结构说明](database.md)
- [API 接口文档](api.md)
- [测试报告](test-report.md)
- [Stage 1 验收报告](acceptance-report.md)

## Stage 3.6 真实模型实验（2026-12-04）

用网页保存的 DeepSeek 配置（`openai_compat` / `deepseek-flash`，来源 `database`，密钥 DPAPI 加密）对 12 条真实 Issue 做了真实分析：固定首条加 11 条分层样本，全部成功并持久化，未扩展到其余 288 条。

- 分析结果新增 `prompt_tokens` / `completion_tokens` / `total_tokens` / `finish_reason` 字段（Alembic `0005_analysis_usage`）；`finish_reason=length` 视为失败（`llm_output_truncated`），不会把截断 JSON 保存为成功结果。
- 12 条合计 57,322 tokens，平均耗时约 17.4 秒；12/12 Schema 通过、12/12 证据校验有效。
- 人工评测记录与样本选择依据保存在原项目产物目录（未随发布副本提供）；发现 3 个 Badcase（子类型英文 slug、低信息量证据引用、任务型 Issue 归类存疑）。
- 用这 17 个真实问题单元运行聚类：阈值 0.30 / 0.25 / 0.20 均未产生候选（最大两两相似度 0.075），没有自动确认任何聚类。
- 截图与原项目产物目录（未随发布副本提供）。

## Stage 3.7 AI 分析质量优化（2026-12-06）

针对 Stage 3.6 的 3 个 Badcase 做体系化修复，不重新调用真实模型、不覆盖任何历史分析：

- **任务性质与产品类型拆成两个维度**：新增 `feedback_nature`（`product_feedback` / `repository_maintenance` / `documentation` / `internal_audit` / `support_question` / `unknown`，Alembic `0006_feedback_nature`）。内部审计不再被迫塞进「功能需求」。
- **子类型受控词典**：`app/analysis_taxonomy.py` 统一规范键（数据库存 ASCII canonical key，前端显示中文标签），Schema 校验 + Prompt 约束 + 后端归一化 + 前端展示四层一致；`workspace_root_validation` 之类自造 slug 会落回 `agent_workspace_root` 或 `other`。
- **证据质量**：在逐字匹配之外新增 `informative` / 相关性启发式 / `verdict`（strong / weak / insufficient）。版本号、系统名、标题等低信息引用会保留在列表中但标记为「证据偏弱 / 需要人工复核」，不会删除引用假装全部有效；相关性明确标注为启发式，不冒充人工结论。
- **可复用评测集**：原项目 `backend/eval/stage37_dataset.json` 记录 12 条真实样本的模型输出、人工确认标签与 Badcase；该文件含真实数据，**未随发布副本提供**。重建与离线评分脚本仍保留：`scripts/build_eval_set.py`、`scripts/eval_offline.py`（不调用模型）。
- 数据核查结论：13 条分析记录 = 12 条成功（282–292、294）+ 1 条失败（293，`llm_output_truncated`）；57,322 tokens 是 12 条成功分析之和，失败记录无可用 token。
- 截图与离线评测结果保存在原项目产物目录（未随发布副本提供）。

## Stage 3.9 人工评测工作台（2026-12-06）

AI 输出、自动规则判断与人工结论分开存储，人工评测不覆盖任何历史分析：

- **数据模型**（Alembic `0007_evaluations`）：`evaluation_cases`（每个 Issue 一个评测样本，`feedback_id` 唯一）、`human_evaluations`（按 `case_id + analysis_id` 唯一，带 revision 与完整维度结论）、`evaluation_events`（保存 / 修改历史，含前后快照）。
- **样本准备**：`POST /api/evaluations/cases/sync` 从已成功的 AI 分析建立样本；12 条真实 Issue 对应 12 个样本（其中 4 条含 Stage 3.6 / 3.8 两个分析版本，按版本对比而不是重复样本）。
- **页面**：`/evaluations` 总览（样本 / 待审核 / 已审核 / 需复核 / Badcase、人工通过率含分子分母、维度分布、Prompt 版本对比）与列表（状态、Issue、类型、Badcase、Prompt 版本筛选）；`/evaluations/[id]` 同时展示原始反馈、AI 结果、旧版 / 新版差异与人工评测表单。
- **人工结论**：分类、任务性质、子类型、问题拆分、证据（逐字匹配 / 信息量 / 相关性 / 支撑度 + 最终 strong / weak / insufficient）、根因、完整度、总体评价与备注；修改任务性质必须写明理由，并发修改用 `expected_revision` 拒绝覆盖。
- **统计口径**：每个维度的分母为已保存的人工评测记录数，分子为其中该维度判为正确的记录数。同一 Issue 的不同分析版本可分别产生记录；唯一 Issue 数和待审核样本数在样本统计中单列。没有已保存记录时比率为空，分母小于 5 显示「数据不足」，不把逐字匹配等同于证据有效。
- 本阶段不调用 DeepSeek、不自动填写结论；Stage 4 产品洞察在后续阶段单独实现。截图保存在原项目产物目录（未随发布副本提供）。

## Stage 3.11 自动评测可信度校准（2026-12-06）

- 版本能力注册表 `backend/app/analysis_versions.py`：显式声明 `stage2-v1` / `stage3.7-v1` 支持的字段，不比较字符串大小；旧版缺少 `feedback_nature` 时判为 `not_evaluable`（`legacy_missing_field`），不计为模型错误，也不单独触发人工复核。
- 历史子类型映射 `LEGACY_SUBTYPE_MAP`：12 条旧子类型 → canonical key；语义明确者标 `alias`，有歧义者标 `ambiguous` 并强制人工复核；数据库原始分析不回写。
- 八维修订：分类以原文为准；问题拆分按「独立目标 / 独立实现 / 独立验收」判断；证据拆为 `exact_match`、`support`、`coverage` 三个指标；总体评价由核心维度错误数、证据支撑与不确定数量确定性聚合，不再直接采信 Judge 的 `overall_verdict`。
- 离线校准：`auto_calibration_batches` + `auto_evaluation_calibrations`（Alembic `0009`），Stage 3.10 原始结果只读保留；`POST /api/auto-evaluations/calibrations` 幂等执行，重复请求复用同一方法版本批次。
- 统计口径：`/calibrations/stats` 同时给出校准批次计数、原始 / 校准后复核标记、八维分布与证据均值；模型批次统计区分 latest-success 与 batch-actual，失败调用未保存的 usage 显示为未知。

**界面**：设置 → 人工评测页新增「Stage 3.11 离线校准」区块（计数、证据指标、复核变化、not_evaluable 原因、运行按钮），评测详情页在自动评测下方展示校准卡片（原始/归一化子类型、证据三指标、八维结论、reason code）。

```
cd backend && .venv/Scripts/python.exe -m pytest -q      # 274 passed
cd frontend && npm test                                   # 30 passed
cd frontend && npx playwright test                        # 29 passed（独立测试库）
python scripts/run_calibration.py                          # 离线校准（不调用模型）
```

## Stage 4 · 产品洞察与可解释优先级（P4.1–P4.2，2026-12-07）

在现有反馈 / 分析 / 聚类 / 评测工作台之上，新增离线「产品洞察」层：不重新分析 Issue、不重新跑自动评测、**本阶段 0 次模型调用**，全部基于数据库已有的 50 条抽样、64 条分析（62 条成功）与本地确定性算法生成。

- **样本**：P4.0-B 的 50 个唯一 Issue，排除 1 条内部审计任务后为 **49 个产品洞察样本**；每个 Issue 只取最新一条 `stage3.7-v1` 成功分析，12 条 stage2-v1 仅作版本追溯。
- **P4.1 归并（Final Fix 后）**：高置信度合并 1 组（#21257+#23258），#21305+#21359 因证据不足降级为待确认候选 → **48 个独立问题、13 个主题、8 组未合并的待确认相似关系**；低置信度不强行合并。
- **P4.2 优先级（p4.2-v2）**：可解释线性评分 `严重程度 30 + 影响范围 25 + 频次 20 + 证据置信 15 + 规避成本 10`；缺失维度不计分，输出已知分与区间，跨阈值标“暂定”。结果 **P0 0、P1 15、P2 12、P3 22（27 条暂定）**；明确不做 RICE，缺失 Reach/Effort/商业影响不伪造。


**Final Fix（2026-12-07）**：针对验收发现的问题完成 8 项修复——规避成本缺失不再计满分并改为区间/暂定等级；证据置信度加入信息量、可支撑比例与问题单元覆盖；#21305+#21359 降级为待确认关系；导出统一到运行期 `artifacts/stage-4/p4.2/` 且字段完整；总览/报告统一 P4.2 口径；`force` 保留历史快照（run 7→8→9）；频次按唯一 Issue 去重；同分排序确定。完整报告保存在原项目产物目录（未随发布副本提供）。
- **页面**：`/insights`（总览）、`/insights/clusters`（问题聚类）、`/insights/trends`（300 条历史基线 + 49 条样本趋势）、`/insights/priorities`（矩阵与明细）、`/insights/priorities/{issue}`（评分依据）、`/insights/report`（完整报告与 CSV/JSON/Markdown 导出）。所有页面只读，不触发模型调用。
- **产物**：运行期导出写入 `artifacts/stage-4/p4.2/`（CSV/JSON/Markdown，需本地生成）；发布副本不包含历史产物。
- **测试**：后端 274 passed、前端 vitest 30 passed、Playwright 29 passed（独立测试库），`tsc` 与 `next build` 通过。

关键限制：49 条是分层便利样本，不能外推为 300 条全量的比例；评论数不等于用户人数；Issue 标签是提交者标注，不等同于经验证的语义分类；相似度是算法分数，不是准确率。

## Stage 3.10 自动评测（2026-12-06）

在人工评测工作台之上增加「规则 + LLM-as-a-Judge」的自动评测，作为人工逐条填表的辅助，不替代人工 Ground Truth：

- **数据模型**（Alembic `0008_auto_evaluations`）：`auto_evaluation_runs`（批次、状态、评审模型 / Prompt、Token、耗时）与 `auto_evaluation_results`（按 `run_id + analysis_id` 唯一，保存八维结论、依据、证据、置信度、复核标记、原始输出与 token）。自动评测不写入 `human_evaluations`，也不修改 `feedback_analyses`。
- **两层评测**：第一层确定性规则（引用逐字匹配、低信息引用、子类型词典、问题单元结构、字段缺失、任务性质冲突）；第二层独立评审 Prompt（不默认相信被评测结论、逐字引用、区分推测与事实、允许 `uncertain`），规则结果可下调 LLM 判定，不会上调。
- **口径**：每条成功分析独立评测（同一 Issue 的不同 Prompt 版本分别评测），失败分析写入 `skipped` 并记录原因；手动触发，页面加载不调用模型；幂等键避免重复批次，失败项可重试。
- **页面**：`/evaluations` 增加自动评测卡片（可评测 / 已完成 / 失败 / 需复核 / Badcase / Token）、维度分布、Prompt 版本对比、批次历史与「开始自动评测」；`/evaluations/[id]` 在 AI 分析与人工评测之间展示当前分析的八维自动结论、规则层摘要与置信度。
- **真实批次**：#1（16 条，完成 13、3 条 `llm_output_truncated`）、#2（重试 3 条，全部成功），最终 16/16 成功、1 条失败分析跳过（#293）；119,747 tokens，平均 23.9s。报告保存在原项目产物目录（未随发布副本提供）。
- **边界**：自动评测是评审模型判断，不是准确率，也不是人工结论；与唯一的 1 条人工评测对照只作参考。截图保存在原项目产物目录（未随发布副本提供）。

## Stage 3.5 范围与边界

Stage 3.5 把模型配置从「只读状态」升级为「网页可管理」：

- Settings 页支持服务商、Base URL、模型、API Key、超时、重试的填写与保存，内置 DeepSeek 预设（`openai_compat` / `https://api.deepseek.com` / `deepseek-flash`）。
- API Key 只提交给后端，使用 Windows DPAPI（当前用户）加密后存入 `ai_provider_configs`；非 Windows 平台回退为受保护的本地密钥文件（`backend/.secrets/`，已加入 `.gitignore`）。页面、接口、日志都不返回完整密钥。
- 生效优先级：网页保存的配置 → 环境变量 → 未配置（或 `LLM_PROVIDER=mock` 的 Mock 模式）。保存后下一次分析立即使用新配置，无需重启后端。
- 连接测试只能由用户点击触发，使用当前已保存配置发送最小化请求，记录延迟、模型与测试时间；修改模型或 Base URL 后旧结果标记为「待重新验证」。
- 本阶段不包含：多用户与权限、密钥轮换审计、自动定时测试。

## Stage 3 范围与边界

Stage 3 新增「问题聚类」：以 Stage 2 的 `problem_units` 为聚类对象（一条 Issue 的多个问题单元可以进入不同聚类），提供四层流程：

1. **重复检测**：正文经空白 / 大小写 / 全半角标准化后完全一致即视为 `exact_duplicate`，仅标记分组，不删除任何原始反馈。
2. **相似候选**：中文按字符二元组、英文按词切分，对标题 + 正文摘要 + 核心问题 + 摘要 + 问题单元文本做 TF-IDF 与余弦相似度，Top-K 配对后生成候选（默认阈值 0.30，可在界面调整）。
3. **严格连通约束**：新成员必须与组内**每一个**成员都达到阈值才允许加入，避免 A~B、B~C 就推断 A~C 的传递性误合并；模型服务商 / 文件格式 / 操作系统等实体冲突会单独标记为「相关但不完全相同」。
4. **人工审核**：候选默认 `proposed`，必须人工确认才成为 `confirmed`。支持改名 / 改摘要、确认、拒绝、合并、拆分、移动成员、移除成员，全部写入 `cluster_review_events`。

关键约束：

- 相似度是**算法分数**，不是模型准确率，也不是「同一问题」的概率；界面与文档均如此标注。
- 不修改原始 Issue 正文，不删除反馈，不覆盖 Stage 2 分析结果；聚类只引用 `feedback_id / analysis_id / problem_unit_index`。
- 无真实 Embedding / LLM 配置时基础聚类仍可运行；本阶段未执行真实模型的聚类命名或摘要（环境无密钥），未使用 Mock 结果冒充真实 AI 聚类。
- 测试样本使用 `960xxx` 编号并明确标记，不计入真实统计。

## Stage 2 范围与边界

Stage 2 新增：可配置的 OpenAI 兼容模型适配层（含 Mock Provider）、单条 / 批量 AI 分析、结构化结果（分类、问题拆分、原文证据、环境信息、根因假设、信息完整度）、证据子串校验、分析任务与进度、历史记录、人工确认 / 修改 / 拒绝、列表与详情的 AI 状态展示。

关键约束：

- 分析结果只追加、不覆盖历史；人工修改保存在 `reviewed_result`，原始 AI 输出保存在 `structured_result` / `raw_model_output`。
- 原文证据由后端逐条校验是否为原始正文的准确子串，未通过的不计为有效证据。
- 真实模型调用只由用户在界面上主动触发；连接测试同理。
- 本阶段**未执行真实模型调用**（环境无任何模型密钥），所有已保存分析均来自 Mock Provider，并在界面标注「Mock 模拟」。
- 不包含：跨 Issue 语义聚类（Stage 3 已实现）、评论正文抓取；完整产品洞察报告已在 Stage 4 实现。

## Stage 1 范围与边界

本阶段包含：中文管理后台、真实数据库统计、反馈列表/搜索/筛选/详情、CSV 预览与导入、批次记录、独立 PostgreSQL 与 Alembic 迁移、自动化测试。

本阶段不包含（后续已在 Stage 2 部分实现）：AI 自动分类与问题拆分（Stage 2 已完成）、语义聚类（Stage 3）、评论正文抓取、多数据源接入、用户体系与权限。

真实数据状态：300 条 Cherry Studio GitHub Issues 已于 2026-12-04 导入本地实例（300 条反馈、1 个导入批次）。发布副本不携带数据库与任何真实反馈内容；本地启动后需自行导入 CSV。

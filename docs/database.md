# 数据库结构说明

- 引擎：PostgreSQL 16（Docker 独立实例，`127.0.0.1:5435`）
- 数据库：`feedback_intelligence_release_dev`（开发）、`feedback_intelligence_release_pytest`（pytest 专用，自动重建）、`feedback_intelligence_release_e2e`（Playwright 专用）
- 迁移：Alembic，当前版本 `0002_stage2_analysis`（Stage 2 增量为 `0002_stage2_analysis`）
- 时区：`timestamptz` 存储，展示层按 `Asia/Shanghai` 渲染

## 实体关系

```
import_batches 1 ──── n feedback_items
   (id)                 (import_batch_id, ON DELETE SET NULL)
```

一个导入批次可关联多条反馈；删除批次不会删除反馈（历史数据保留，`import_batch_id` 置空）。

## feedback_items（用户反馈主表）

| 列 | 类型 | 约束 | 说明 |
| --- | --- | --- | --- |
| `id` | bigint | PK, identity | 内部主键 |
| `issue_key` | varchar(255) | NOT NULL, UNIQUE `uq_feedback_items_issue_key` | 唯一业务键，如 `github_issue:123` |
| `issue_number` | integer | NOT NULL | GitHub Issue 编号 |
| `source_type` | varchar(32) | NOT NULL, default `github_issue` | 来源类型 |
| `source_name` | varchar(128) | NOT NULL, default `Cherry Studio` | 来源展示名 |
| `repository` | varchar(255) | NULL | 仓库，如 `CherryHQ/cherry-studio` |
| `title` | text | NOT NULL | 标题 |
| `body` | text | NULL | 原始正文（不改写，允许为空） |
| `state` | varchar(16) | NOT NULL, default `unknown` | `open` / `closed` / `unknown` |
| `author` | varchar(255) | NULL | 作者 |
| `url` | text | NULL | GitHub 原始链接 |
| `labels` | jsonb | NOT NULL, default `[]` | 标签数组 |
| `comment_count` | integer | NOT NULL, default 0 | 评论数 |
| `issue_created_at` | timestamptz | NULL | Issue 创建时间 |
| `issue_updated_at` | timestamptz | NULL | Issue 更新时间 |
| `raw_payload` | jsonb | NOT NULL, default `{}` | CSV 原始行，逐字段保留 |
| `created_at` | timestamptz | NOT NULL, default `now()` | 入库时间 |
| `updated_at` | timestamptz | NOT NULL, default `now()` | 记录更新时间 |
| `import_batch_id` | bigint | FK → `import_batches.id`, `ON DELETE SET NULL` | 来源批次 |

约束与索引：

```sql
UNIQUE (issue_key)
UNIQUE (source_type, issue_number)          -- uq_feedback_items_source_issue
CREATE INDEX ix_feedback_items_state             ON feedback_items (state);
CREATE INDEX ix_feedback_items_source_type       ON feedback_items (source_type);
CREATE INDEX ix_feedback_items_issue_created_at  ON feedback_items (issue_created_at);
CREATE INDEX ix_feedback_items_import_batch_id   ON feedback_items (import_batch_id);
CREATE INDEX ix_feedback_items_labels_gin        ON feedback_items USING gin (labels);
CREATE INDEX ix_feedback_items_title_trgm        ON feedback_items USING gin (title gin_trgm_ops);
CREATE INDEX ix_feedback_items_body_trgm         ON feedback_items USING gin (body  gin_trgm_ops);
```

设计要点：

- **唯一性双保险**：`issue_key` 与 `(source_type, issue_number)` 两个唯一约束；导入使用 `INSERT ... ON CONFLICT (issue_key) DO NOTHING`，重复导入与并发导入都不会产生重复行。
- **原文不丢失**：`body` 原样入库；`raw_payload` 保存整行 CSV（含未识别列），用于追溯导入时的原始值。
- **标签查询**：JSONB + GIN 支持 `labels ?| array[...]`（any）与 `labels ?& array[...]`（all）。
- **模糊搜索**：`pg_trgm` 扩展在迁移中创建，标题/正文 `ILIKE '%kw%'` 走 trigram 索引。

## import_batches（导入批次）

| 列 | 类型 | 约束 | 说明 |
| --- | --- | --- | --- |
| `id` | bigint | PK, identity | 批次 ID |
| `filename` | varchar(255) | NOT NULL | 上传文件名 |
| `file_size` | integer | NOT NULL, default 0 | 字节数 |
| `file_checksum` | varchar(64) | NULL | SHA-256，提交时校验内容一致 |
| `source_name` | varchar(128) | NOT NULL | 本批来源名 |
| `status` | varchar(16) | NOT NULL, default `pending` | `completed` / `failed` |
| `total_rows` | integer | NOT NULL, default 0 | CSV 数据行数 |
| `imported_count` | integer | NOT NULL, default 0 | 新增成功数 |
| `skipped_count` | integer | NOT NULL, default 0 | 跳过的重复行数 |
| `failed_count` | integer | NOT NULL, default 0 | 异常行数 |
| `duplicate_count` | integer | NOT NULL, default 0 | 重复行数（含文件内与库内） |
| `errors` | jsonb | NOT NULL, default `[]` | 逐行失败原因 |
| `warning_count` | integer | NOT NULL, default 0 | 告警行数 |
| `created_at` | timestamptz | NOT NULL, default `now()` | 批次创建时间 |
| `completed_at` | timestamptz | NULL | 完成时间 |

```sql
CREATE INDEX ix_import_batches_created_at ON import_batches (created_at);
```

导入成功时 `imported + skipped + failed = total_rows`，总览页与批次表使用同一套计数口径。

## analysis_runs（AI 分析任务）

| 列 | 类型 | 说明 |
| --- | --- | --- |
| `id` | BIGSERIAL PK | 任务编号 |
| `status` | VARCHAR(20) | `queued` / `running` / `completed` / `partial` / `failed` / `interrupted` |
| `mode` | VARCHAR(20) | `single` / `batch` / `retry` |
| `total_count` | INTEGER | 任务包含的反馈数 |
| `completed_count` | INTEGER | 成功数 |
| `failed_count` | INTEGER | 失败数 |
| `provider` / `model` | VARCHAR | 实际使用的 Provider 与模型（如 `mock` / `mock-stage2`） |
| `prompt_version` | VARCHAR(40) | Prompt 版本 |
| `error_message` | TEXT | 整体失败原因 |
| `started_at` / `finished_at` / `created_at` | TIMESTAMPTZ | 时间线 |

索引：`created_at`、`status`。

## feedback_analyses（单条反馈的分析结果，保留历史）

| 列 | 类型 | 说明 |
| --- | --- | --- |
| `id` | BIGSERIAL PK | 分析编号 |
| `feedback_id` | BIGINT FK → `feedback_items`（CASCADE） | 被分析反馈；**不修改原反馈** |
| `analysis_run_id` | BIGINT FK → `analysis_runs`（SET NULL） | 所属任务 |
| `prompt_version` / `provider` / `model` | VARCHAR | 可追溯的调用信息 |
| `analysis_status` | VARCHAR(20) | `success` / `failed` |
| `feedback_type` / `feedback_subtype` | VARCHAR | 分类结果 |
| `summary` / `core_problem` | TEXT | 一句话摘要与核心问题 |
| `structured_result` | JSONB | 结构化结果（问题拆分、证据、环境、根因、完整度） |
| `raw_model_output` | TEXT | 模型原始输出，便于审计 |
| `evidence_validation_status` | VARCHAR(20) | `valid` / `partial` / `invalid` / `insufficient` |
| `evidence_validation` | JSONB | 逐条证据校验结果 |
| `review_status` | VARCHAR(20) | `pending` / `confirmed` / `modified` / `rejected` / `needs_recheck` |
| `reviewed_result` | JSONB | 人工修改后的结果（与 `structured_result` 并存） |
| `review_note` / `review_history` / `reviewed_at` | TEXT / JSONB / TIMESTAMPTZ | 审核说明、变更历史、审核时间 |
| `error_message` | TEXT | 失败原因（`[code] message`） |
| `latency_ms` | INTEGER | 模型调用耗时 |
| `prompt_tokens` / `completion_tokens` / `total_tokens` | INTEGER | 模型返回的 Token 用量（Stage 3.6，迁移 `0005_analysis_usage`） |
| `feedback_nature` | VARCHAR(32) | 任务性质维度（Stage 3.7，迁移 `0006_feedback_nature`）：product_feedback / repository_maintenance / documentation / internal_audit / support_question / unknown；旧记录为 NULL，不做回填 |
| `finish_reason` | VARCHAR(32) | `stop` / `length` / `content_filter`；`length` 不计为成功 |
| `created_at` / `updated_at` | TIMESTAMPTZ | |

索引：`(feedback_id, created_at)`、`review_status`、`analysis_run_id`。

## analysis_run_items（任务内每条反馈的执行状态）

| 列 | 类型 | 说明 |
| --- | --- | --- |
| `id` | BIGSERIAL PK | |
| `run_id` | BIGINT FK → `analysis_runs`（CASCADE） | |
| `feedback_id` | BIGINT FK → `feedback_items`（CASCADE） | |
| `analysis_id` | BIGINT FK → `feedback_analyses`（SET NULL） | 成功时指向结果 |
| `status` | VARCHAR(20) | `pending` / `running` / `success` / `failed` |
| `attempts` | INTEGER | 尝试次数 |
| `error_message` | TEXT | 单条失败原因 |

约束：`UNIQUE(run_id, feedback_id)`（同任务内不重复）；索引 `(run_id, status)`、`feedback_id`。

> 设计取舍：`structured_result` 保存 AI 原始结果，`reviewed_result` 保存人工修订结果，两者都不覆盖；同一反馈可有多条 `feedback_analyses`，按 `created_at` 取最新。Stage 1 的 `feedback_items` / `import_batches` 未做任何列删除或数据改写。

## 迁移管理

```bash
cd backend
.venv\Scripts\python -m alembic upgrade head        # 应用迁移
.venv\Scripts\python -m alembic current             # 当前版本
# 迁移入口会校验当前连接的发布实例标识及库名。按技术手册选择目标库。
.venv\Scripts\python -m alembic revision -m "xxx"   # 新增迁移
```

迁移文件：[0001_initial.py](../backend/alembic/versions/0001_initial.py)、[0002_stage2_analysis.py](../backend/alembic/versions/0002_stage2_analysis.py)、[0003_clusters.py](../backend/alembic/versions/0003_clusters.py)。`alembic/env.py` 从 `app.config` 读取 `DATABASE_URL`，与运行时配置同源。

pytest 使用独立数据库 `feedback_intelligence_release_pytest`。夹具检查 URL 和发布实例标识后执行 `DROP/CREATE DATABASE`，再 `alembic upgrade head`，确保每次测试都验证迁移本身可用。

## 数据持久化验证

- Docker 命名卷 `feedback-intelligence-release-pgdata`，`docker compose down` 不删除卷，数据保留。
- 测试 `test_data_persists_in_new_connection` 使用新连接读取已提交数据，验证提交而非会话缓存。
- 备份：`docker exec feedback-intelligence-release-postgres pg_dump -U feedback feedback_intelligence_release_dev > backup.sql`。

## cluster_runs（聚类任务）

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| id | bigint PK | |
| status | varchar(16) | queued / running / completed / partial / failed / interrupted |
| total_items | int | 参与聚类的问题单元数 |
| processed_items | int | 已处理数 |
| candidate_count | int | 生成的候选组数 |
| algorithm | varchar(64) | `tfidf_char_ngram` |
| algorithm_version | varchar(32) | `stage3-v1` |
| parameters | jsonb | 阈值、最小成员数、diagnostics |
| error_message | text | 失败原因 |
| idempotency_key | varchar(128) | 幂等键（唯一） |
| started_at / finished_at / created_at | timestamptz | |

## issue_clusters（问题聚类组）

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| id | bigint PK | |
| name | varchar(255) | 组名（可人工修改） |
| summary | text | 核心问题摘要 |
| status | varchar(16) | proposed / confirmed / rejected / archived |
| generation_method | varchar(32) | algorithmic / manual_split / manual_merge |
| algorithm_version | varchar(32) | |
| cluster_run_id | bigint FK→cluster_runs | SET NULL |
| feedback_type | varchar(64) | 多数反馈类型 |
| member_count / feedback_count | int | 汇总（审核时重算） |
| avg_similarity | float | 算法平均相似度 |
| doubts | jsonb | 需人工确认的疑点 |
| created_at / updated_at | timestamptz | |

## cluster_memberships（问题单元与聚类的关系）

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| id | bigint PK | |
| cluster_id | bigint FK→issue_clusters | CASCADE |
| feedback_id | bigint FK→feedback_items | CASCADE，原始反馈不删除 |
| analysis_id | bigint FK→feedback_analyses | CASCADE |
| problem_unit_index | int | 指向 structured_result.problem_units 下标 |
| similarity_score | float | 算法分（0–1） |
| relationship_type | varchar(32) | exact_duplicate / same_problem / related_problem / same_feature_area / not_same_problem |
| membership_status | varchar(16) | pending / confirmed / rejected / removed |
| evidence | jsonb | 原文引用、支持理由、Issue 编号等 |
| unit_snapshot | jsonb | 生成时的单元快照，避免后续变化导致不可追溯 |
| created_at / updated_at | timestamptz | |

约束：`UNIQUE(cluster_id, feedback_id, analysis_id, problem_unit_index)` 防止重复成员；部分唯一索引 `uq_confirmed_membership_unit` 保证同一问题单元只能属于一个已确认聚类。

## cluster_review_events（聚类审核历史）

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| id | bigint PK | |
| cluster_id | bigint FK→issue_clusters | CASCADE |
| action | varchar(32) | created / rename / confirm / reject / archive / merge_in / merge_out / split_in / split_out / member_add / member_remove / member_move_in / member_move_out |
| actor | varchar(64) | 操作者（当前为 `system` / 人工操作标记） |
| before_state / after_state | jsonb | 操作前后快照 |
| reason | text | 操作原因 |
| created_at | timestamptz | 显式 UTC 时间，保证事件顺序 |

聚类结果全部为追加式记录，不修改 `feedback_items` 与 `feedback_analyses`；合并、拆分、移动、移除均保留历史成员行与审核事件。

## ai_provider_configs（网页模型配置，Stage 3.5）

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `id` | bigint PK | |
| `provider` | varchar(40) | 目前仅 `openai_compat` |
| `base_url` | varchar(500) | OpenAI 兼容接口地址 |
| `model` | varchar(200) | 模型名称，如 `deepseek-flash` |
| `encrypted_api_key` | text | DPAPI / Fernet 密文，带 `dpapi:` 前缀 |
| `key_masked` | varchar(40) | 仅首尾片段的掩码，供页面展示 |
| `key_scheme` | varchar(20) | `dpapi` / `fernet` |
| `timeout_seconds` | numeric(6,2) | 单次请求超时 |
| `max_retries` | integer | 最大重试次数 |
| `is_enabled` | boolean | 是否启用 |
| `last_test_ok` / `last_test_message` / `last_test_model` / `last_test_latency_ms` / `last_test_at` | | 最近一次连接测试状态（不含请求内容） |
| `last_test_fingerprint` | varchar(64) | 测试时的配置指纹，用于判断结果是否过期 |
| `created_at` / `updated_at` | timestamptz | |

约束：数据库不保存明文密钥；迁移 `0004_ai_provider_configs` 创建表与索引。查询时只取最近更新的启用行，清除配置即删除该行。

## 历史数据字段修复

`feedback_items.raw_payload` 保存导入时的完整原始 CSV 行，因此即使类型化列因旧版导入器缺少表头别名而为空，也可以从原始行安全恢复：

```bash
cd backend
.venv/Scripts/python.exe scripts/repair_feedback_fields.py --apply
```

修复规则：只补 `body` / `author` / `comment_count` / `issue_created_at` / `issue_updated_at` 等空值，不覆盖已有内容，不删除记录，不触碰分析与聚类数据，可重复执行。

## evaluation_cases（人工评测样本，Stage 3.9）

| 列 | 类型 | 说明 |
| --- | --- | --- |
| `id` | bigserial | 主键 |
| `feedback_id` | bigint FK → `feedback_items.id` | 唯一，每个 Issue 一个样本 |
| `issue_number` | integer | 冗余便于搜索 |
| `status` | varchar(24) | `pending_review` / `reviewed` / `needs_recheck` |
| `sample_group` | varchar(32) | `stage3.6` / `stage3.8` / `multi_version` / `single` |
| `created_at` / `updated_at` | timestamptz | |

迁移 `0007_evaluations` 创建，索引：`feedback_id` 唯一、`status`、`issue_number`。

## human_evaluations（人工评测结论）

| 列 | 类型 | 说明 |
| --- | --- | --- |
| `id` | bigserial | 主键 |
| `case_id` | bigint FK → `evaluation_cases.id` ON DELETE CASCADE | |
| `analysis_id` | bigint FK → `feedback_analyses.id` ON DELETE CASCADE | 评价的分析版本 |
| `reviewer` | varchar(120) | 评测人 |
| `classification_verdict` / `nature_verdict` / `subtype_verdict` / `segmentation_verdict` / `evidence_verdict` / `root_cause_verdict` / `completeness_verdict` / `overall_verdict` | varchar | 人工结论 |
| `nature_expected` / `subtype_expected` | varchar | 人工修正值（可空） |
| `reviewer_notes` | text | 备注 / 修改理由 |
| `is_badcase` | boolean | 人工 Badcase 标记 |
| `revision` | integer | 乐观锁版本，每次保存 +1 |
| `created_at` / `updated_at` | timestamptz | |

唯一约束 `(case_id, analysis_id)`：同一版本只保留一条最新结论，历史在事件表。

## evaluation_events（审核历史）

| 列 | 类型 | 说明 |
| --- | --- | --- |
| `id` | bigserial | 主键 |
| `evaluation_id` | bigint FK → `human_evaluations.id` ON DELETE CASCADE | |
| `case_id` | bigint FK → `evaluation_cases.id` ON DELETE CASCADE | |
| `action` | varchar(32) | `case_created` / `evaluation_created` / `evaluation_updated` |
| `actor` | varchar(120) | 操作人 |
| `before_state` / `after_state` | jsonb | 结论快照 |
| `reason` | text | 修改说明 |
| `created_at` | timestamptz | |

约束：人工评测只引用分析与反馈，不修改 `feedback_items` / `feedback_analyses`；样本状态由服务层根据「是否存在人工结论 + 结论是否对应最新分析」刷新，旧版本结论不会计入当前版本通过率。

## auto_evaluation_runs（自动评测批次，Stage 3.10）

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| id | bigint PK | 批次编号 |
| status | varchar | `queued` / `running` / `completed` / `partial` / `failed` |
| mode | varchar | `full` / `retry` |
| judge_provider / judge_model | varchar | 评审模型来源，与网页配置一致 |
| prompt_version | varchar | 当前为 `auto-eval-v1` |
| total_count / completed_count / failed_count / skipped_count | int | 目标与计数 |
| prompt_tokens / completion_tokens / total_tokens | int | Token 消耗 |
| duration_ms | int | 批次耗时 |
| idempotency_key | varchar | 防重复批次 |
| parameters | jsonb | 触发参数 |
| error_message / created_at / started_at / finished_at | | 错误与时间 |

## auto_evaluation_results（自动评测结果，Stage 3.10）

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| id | bigint PK | |
| run_id | bigint FK → auto_evaluation_runs（CASCADE） | 所属批次 |
| analysis_id | bigint FK → feedback_analyses（CASCADE） | 被评测分析 |
| feedback_id | bigint FK → feedback_items（CASCADE） | 冗余便于筛选 |
| status | varchar | `success` / `failed` / `skipped` |
| skip_reason / error_message | text | 跳过或失败原因 |
| dimensions | jsonb | 八维结论、依据、证据、置信度 |
| rule_findings | jsonb | 规则层检查结果 |
| overall_verdict / overall_basis / confidence | | 汇总结论 |
| needs_human_review / is_badcase | boolean | 复核与 Badcase 标记 |
| judge_raw_output | text | 评审模型原始输出 |
| prompt/completion/total_tokens、latency_ms | | 单条消耗 |
| created_at / updated_at | timestamptz | |

约束：`UNIQUE(run_id, analysis_id)`；索引 `analysis_id`、`(run_id, status)`、`needs_human_review`。迁移：`0008_auto_evaluations`（down_revision `0007_evaluations`）。


## Stage 3.11 校准表（Alembic `0009_calibrations`）

**auto_calibration_batches**：`id`、`method_version`、`status`、`total_count`、`evaluable_count`、`partial_count`、`not_evaluable_count`、`needs_review_count`、`changed_count`、`notes JSONB`、`superseded_by_batch_id`（自引用 FK，`0010` 新增）、`error_message`（`0010` 新增）、`created_at`。历史批次保留执行计数，当前有效批次由「未被替代且拥有结果行」判定。

**auto_evaluation_calibrations**：`id`、`batch_id`（FK，级联）、`result_id`（FK `auto_evaluation_results`，级联）、`analysis_id`（FK，级联）、`method_version`、`dimensions JSONB`、`overall_verdict`、`needs_human_review`、`evaluability`、`reason_codes JSONB`、`evidence_metrics JSONB`、`subtype_original`、`subtype_normalized`、`subtype_label`、`subtype_mapping_confidence`、`created_at`；唯一约束 `(result_id, method_version)`，索引 `batch_id`、`analysis_id`、`needs_human_review`。

Stage 3.10 的 `auto_evaluation_results` 只读保留，校准不改写原始八维结论与 Judge 输出。

## Stage 4 洞察与优先级表

### insight_runs / insight_problems / insight_problems / insight_problem_members / insight_themes（P4.1，`0011_insights`）

快照式存储：每次 `compute` 生成一组 `insight_runs`，问题、聚类、成员、主题均关联 `run_id`，旧的 run 保留用于追溯；`insight_problems.issue_number` 唯一约束在单个 run 内生效，保证同一 Issue 不重复计数。

### impact_observations（P4.2，`0012_priorities`）

每条成功分析一条：`analysis_id` 唯一，`issue_number / type / module / severity_signal / scope_signal / workaround / recurrence / evidence_quote / signals JSONB / missing_dimensions`。

### priority_assessments（P4.2，`0012_priorities`）

`issue_number` 唯一，`score / priority_level / dimensions JSONB（含得分与满分）/ rationale / missing_dimensions / method_version=p4.2-v1 / computed_at`。重算时整表重建，保证可复现；不修改任何反馈、分析、评测或配置数据。


## Final Fix（迁移 0013）

- `priority_assessments`：新增 `priority_level_high`、`priority_tentative`、`score_low`、`score_high`。
- `insight_runs`：新增 `superseded_by_run_id`（自引用 FK），移除 `method_version` 唯一约束；历史快照保留，当前 run 由 `superseded_by_run_id IS NULL` 判定。
- 迁移 `0013_final_fix` 为增量迁移，已应用；回滚 SQL 在迁移 `downgrade()` 中。

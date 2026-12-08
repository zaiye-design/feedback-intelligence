# API 接口文档

- Base URL：`http://127.0.0.1:8103/api`
- 交互式文档：`http://127.0.0.1:8103/api/docs`（Swagger UI）、`/api/redoc`；机器可读 OpenAPI：`http://127.0.0.1:8103/api/openapi.json`
- 编码：`application/json; charset=utf-8`；上传接口使用 `multipart/form-data`
- 时间：ISO 8601，带时区偏移（数据库以 UTC 存储，接口按 +08:00 输出）

## 统一错误响应

所有业务错误返回同一结构，HTTP 状态码与 `error.code` 同时表达语义：

```json
{
  "error": {
    "code": "feedback_not_found",
    "message": "反馈不存在",
    "details": null
  }
}
```

参数校验失败（FastAPI/Pydantic）同样被包装成该结构，`code = "validation_error"`，`details` 内为逐字段错误。

| code | HTTP | 含义 |
| --- | --- | --- |
| `validation_error` | 422 | 查询参数 / 请求体校验失败 |
| `http_error` | 404 | 未定义的路径或方法 |
| `feedback_not_found` | 404 | 反馈 ID 不存在 |
| `batch_not_found` | 404 | 导入批次不存在 |
| `unsupported_file_type` | 415 | 非 `.csv` / `.txt` 文件 |
| `file_too_large` | 413 | 超过 20 MB |
| `empty_file` | 422 | 上传内容为空 |
| `csv_empty` | 422 | CSV 无可识别列 |
| `csv_no_rows` | 422 | CSV 无数据行 |
| `missing_required_columns` | 422 | 缺少 Issue 编号或标题列，`details` 为缺字段中文名 |
| `invalid_rows_present` | 409 | `skip_invalid=false` 且存在异常行，`details.invalid_rows` 为行号 |
| `duplicates_present` | 409 | `skip_duplicates=false` 且存在重复行 |
| `invalid_preview_id` | 400 | 预览 ID 格式非法 |
| `preview_expired` | 410 | 预览不存在或超过有效期（120 分钟） |
| `preview_corrupted` | 409 | 暂存文件校验和不一致（预览后文件被改动） |
| `internal_error` | 500 | 未预期异常，已记录服务端日志 |

---

## 1. 健康检查

`GET /api/health`

```json
{
  "status": "ok",
  "database": "up",
  "app": "Feedback Intelligence",
  "version": "1.0.0-stage1",
  "time": "2026-12-03T12:01:05.042867Z"
}
```

数据库不可达时 `database` 为 `"down"`，`status` 为 `"degraded"`（HTTP 200，便于监控区分）。

---

## 2. 数据总览统计

`GET /api/stats/overview`

全部数值来自 `feedback_items` / `import_batches` 实时聚合，无缓存、无虚构值。

```json
{
  "total_feedback": 8,
  "imported_total": 8,
  "open_issues": 6,
  "closed_issues": 2,
  "other_issues": 0,
  "source_count": 1,
  "label_total": 7,
  "by_source": [{ "source": "Cherry Studio", "count": 8 }],
  "by_state": [{ "state": "open", "count": 6 }, { "state": "closed", "count": 2 }],
  "last_import_at": "2026-12-03T20:00:47.236783+08:00",
  "recent_imports": [
    {
      "id": 5,
      "filename": "e2e-feedback.csv",
      "status": "completed",
      "total_rows": 10,
      "imported_count": 8,
      "skipped_count": 1,
      "failed_count": 1,
      "created_at": "2026-12-03T20:00:47.236783+08:00",
      "completed_at": "2026-12-03T20:00:47.253431+08:00"
    }
  ],
  "recent_feedback": [
    {
      "id": 40,
      "issue_number": 950009,
      "title": "希望增加对话分组功能",
      "state": "open",
      "source_name": "Cherry Studio",
      "author": "e2e_user",
      "created_at": "2024-05-10T18:05:00+08:00"
    }
  ],
  "has_data": true
}
```

字段说明：

| 字段 | 说明 |
| --- | --- |
| `total_feedback` | 反馈主表总数 |
| `imported_total` | 通过导入批次写入的数量（`import_batch_id` 非空） |
| `open_issues` / `closed_issues` / `other_issues` | 按规范化状态计数 |
| `source_count` / `by_source` | 不同来源数量与分布 |
| `label_total` | 去重标签总数 |
| `recent_imports` | 最近 5 个批次 |
| `recent_feedback` | 按 Issue 创建时间倒序的最近 5 条 |
| `has_data` | 前端空状态判断依据 |

---

## 3. 反馈列表

`GET /api/feedback`

| 参数 | 类型 | 默认 | 说明 |
| --- | --- | --- | --- |
| `page` | int ≥1 | 1 | 页码 |
| `page_size` | int 1–100 | 20 | 每页条数 |
| `title` | string ≤200 | — | 标题包含关键词（不区分大小写） |
| `body` | string ≤200 | — | 正文包含关键词 |
| `keyword` | string ≤200 | — | 标题或正文包含关键词 |
| `state` | string | — | 状态，逗号分隔多选 |
| `source` | string | — | 来源名称，逗号分隔多选 |
| `label` | string | — | 标签，逗号分隔多选 |
| `label_mode` | `any` \| `all` | any | 多标签匹配方式 |
| `author` | string ≤200 | — | 作者包含关键词 |
| `sort` | enum | `created_desc` | `created_desc` / `created_asc` / `updated_desc` / `comments_desc` |
| `analysis_status` | enum | `all` | `all` / `none`（未分析）/ `analyzed` / `running` / `failed` / `pending` / `confirmed` / `modified` / `rejected` / `needs_recheck` |

示例：`GET /api/feedback?page=1&page_size=20&title=Ollama&state=open&label=bug`

```json
{
  "items": [
    {
      "id": 40,
      "issue_key": "github_issue:950009",
      "issue_number": 950009,
      "source_type": "github_issue",
      "source_name": "Cherry Studio",
      "title": "希望增加对话分组功能",
      "state": "open",
      "author": "e2e_user",
      "labels": ["enhancement", "ux"],
      "comment_count": 6,
      "url": "https://github.com/CherryHQ/cherry-studio/issues/950009",
      "issue_created_at": "2024-05-10T18:05:00+08:00",
      "issue_updated_at": "2024-05-11T17:40:00+08:00",
      "created_at": "2026-12-03T20:00:47.236783+08:00",
      "body_excerpt": "会话列表越来越长，希望能按项目或主题对会话分组管理。",
      "analysis_active": false,
      "analysis": {
        "id": 62,
        "analysis_status": "success",
        "review_status": "pending",
        "feedback_type": "功能需求",
        "provider": "mock",
        "model": "mock-stage2",
        "evidence_validation_status": "valid",
        "created_at": "2026-12-03T21:23:06.257377+08:00"
      }
    }
  ],
  "pagination": { "page": 1, "page_size": 1, "total": 8, "total_pages": 8 },
  "facets": {
    "states": [{ "value": "open", "count": 6 }, { "value": "closed", "count": 2 }],
    "sources": [{ "value": "Cherry Studio", "count": 8 }],
    "labels": [{ "value": "bug", "count": 4 }]
  },
  "applied_filters": {
    "title": "Ollama",
    "body": null,
    "keyword": null,
    "state": ["open"],
    "source": [],
    "label": ["bug"],
    "label_mode": "any",
    "analysis_status": "all",
    "sort": "created_desc"
  }
}
```

`facets` 始终基于全表统计，不受当前筛选影响，用于筛选下拉项计数。

---

## 4. 反馈详情

`GET /api/feedback/{feedback_id}`

在列表字段基础上增加：`body`（原始正文）、`repository`、`raw_payload`（CSV 原始行键值）、`updated_at`（记录更新时间）、`import_batch_id`。

```json
{
  "id": 40,
  "issue_key": "github_issue:950009",
  "issue_number": 950009,
  "source_type": "github_issue",
  "source_name": "Cherry Studio",
  "title": "希望增加对话分组功能",
  "state": "open",
  "author": "e2e_user",
  "labels": ["enhancement", "ux"],
  "comment_count": 6,
  "url": "https://github.com/CherryHQ/cherry-studio/issues/950009",
  "issue_created_at": "2024-05-10T18:05:00+08:00",
  "issue_updated_at": "2024-05-11T17:40:00+08:00",
  "created_at": "2026-12-03T20:00:47.236783+08:00",
  "body_excerpt": "会话列表越来越长，希望能按项目或主题对会话分组管理。",
  "body": "会话列表越来越长，希望能按项目或主题对会话分组管理。",
  "repository": "CherryHQ/cherry-studio",
  "raw_payload": {
    "Issue编号": "950009",
    "标题": "希望增加对话分组功能",
    "正文": "会话列表越来越长，希望能按项目或主题对会话分组管理。",
    "状态": "open",
    "作者": "e2e_user",
    "标签": "enhancement, ux",
    "评论数": "6",
    "创建时间": "2024-05-10 18:05:00",
    "更新时间": "2024-05-11 17:40:00",
    "链接": "https://github.com/CherryHQ/cherry-studio/issues/950009"
  },
  "updated_at": "2026-12-03T20:00:47.236783+08:00",
  "import_batch_id": 5
}
```

不存在的 ID 返回 404 `feedback_not_found`。

---

## 5. CSV 导入预览

`POST /api/import/preview`，`multipart/form-data`

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `file` | file | ✅ | `.csv` / `.txt`，≤20 MB |
| `source_name` | string | — | 覆盖默认来源名称 |

该接口只解析、校验、暂存，不写业务表。

```json
{
  "preview_id": "8f14e45fceea167a5a36dedd4bea2543",
  "filename": "e2e-feedback.csv",
  "encoding": "utf-8-sig",
  "delimiter": ",",
  "file_size": 2581,
  "file_checksum": "42704fb5a0afae9f29606d8332afa7c7052683bccfb2639a78290a280d4c4d1b",
  "columns": [{ "key": "issue_number", "header": "Issue编号", "required": true }],
  "missing_required": [],
  "unknown_headers": [],
  "summary": {
    "total_rows": 10,
    "valid_rows": 8,
    "invalid_rows": 1,
    "duplicate_rows": 1,
    "duplicate_in_file": 1,
    "duplicate_in_database": 0,
    "warning_rows": 2
  },
  "rows": [
    {
      "row_number": 2,
      "status": "valid",
      "issue_number": 950001,
      "title": "无法连接本地 Ollama 服务",
      "state": "open",
      "author": "e2e_user",
      "labels": ["bug", "连接"],
      "comment_count": 4,
      "created_at": "2024-05-01T18:00:00+08:00",
      "body_length": 68,
      "errors": [],
      "warnings": []
    }
  ],
  "errors": [{ "row_number": 6, "issue_number": null, "messages": ["缺少 Issue 编号"] }],
  "warnings": [{ "row_number": 7, "issue_number": 950001, "messages": ["文件内重复的 Issue 编号，仅导入第一条"] }],
  "can_commit": true,
  "expires_at": "2026-12-03T22:00:47+08:00",
  "detected_source": "Cherry Studio"
}
```

`rows` 最多返回 `PREVIEW_ROW_LIMIT`（默认 20）行，`summary` 统计全部行。`can_commit=false` 表示无有效行或缺少必需列。

---

## 6. 执行正式导入

`POST /api/import/commit`，`application/json`

```json
{
  "preview_id": "8f14e45fceea167a5a36dedd4bea2543",
  "source_name": "Cherry Studio",
  "skip_invalid": true,
  "skip_duplicates": true
}
```

| 字段 | 默认 | 说明 |
| --- | --- | --- |
| `preview_id` | — | 预览接口返回的 ID（8–64 字符） |
| `source_name` | 预览时来源 | 覆盖来源名称 |
| `skip_invalid` | true | false 时若有异常行返回 409 |
| `skip_duplicates` | true | false 时若有重复行返回 409 |

响应：

```json
{
  "batch": {
    "id": 5,
    "filename": "e2e-feedback.csv",
    "file_size": 2581,
    "file_checksum": "42704fb5...",
    "source_name": "Cherry Studio",
    "status": "completed",
    "total_rows": 10,
    "imported_count": 8,
    "skipped_count": 1,
    "failed_count": 1,
    "duplicate_count": 1,
    "warning_count": 2,
    "created_at": "2026-12-03T20:00:47.236783+08:00",
    "completed_at": "2026-12-03T20:00:47.253431+08:00",
    "errors": [{ "row_number": 6, "message": "缺少 Issue 编号" }]
  },
  "imported": 8,
  "skipped": 1,
  "failed": 1,
  "message": "导入完成：新增 8 条，跳过 1 条，失败 1 条。"
}
```

一次导入 = 一个数据库事务：写入反馈、写入批次、回填统计同时成功或同时回滚。重复 Issue 由唯一约束兜底（`ON CONFLICT DO NOTHING`），并发导入也不会产生重复。

---

## 7. 导入批次列表

`GET /api/import/batches?page=1&page_size=20`

```json
{
  "items": [
    {
      "id": 5,
      "filename": "e2e-feedback.csv",
      "file_size": 2581,
      "file_checksum": "42704fb5...",
      "source_name": "Cherry Studio",
      "status": "completed",
      "total_rows": 10,
      "imported_count": 8,
      "skipped_count": 1,
      "failed_count": 1,
      "duplicate_count": 1,
      "warning_count": 2,
      "created_at": "2026-12-03T20:00:47.236783+08:00",
      "completed_at": "2026-12-03T20:00:47.253431+08:00"
    }
  ],
  "pagination": { "page": 1, "page_size": 20, "total": 1, "total_pages": 1 }
}
```

## 8. 导入批次详情

`GET /api/import/batches/{batch_id}` —— 在列表字段上增加 `errors`（逐行失败原因数组）。不存在返回 404 `batch_not_found`。

## 9. 导入模块自检

`GET /api/import/health`

```json
{
  "staging_dir": ".staging",
  "staging_writable": true,
  "max_upload_mb": 20,
  "pending_files": 0,
  "ttl_minutes": 120
}
```

`staging_writable=false` 或 `pending_files` 异常增长说明暂存目录权限或清理逻辑有问题。


---

# Stage 2：AI 分析接口

所有接口沿用统一错误响应：`{"error": {"code", "message", "details"}}`。

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/ai/config` | 模型配置状态（不返回明文密钥） |
| PUT | `/api/ai/config` | 保存网页模型配置（写入 DB，密钥加密） |
| DELETE | `/api/ai/config` | 清除网页配置，回退到环境变量 / Mock |
| POST | `/api/ai/test-connection` | 主动测试当前生效配置的模型连接 |
| POST | `/api/feedback/{id}/analyze` | 单条反馈 AI 分析（202） |
| POST | `/api/analysis/runs` | 批量分析（≤20 条，202） |
| GET | `/api/analysis/runs` | 任务列表 |
| GET | `/api/analysis/runs/{run_id}` | 任务进度与逐条状态 |
| POST | `/api/analysis/runs/{run_id}/retry` | 重试任务中失败的反馈 |
| GET | `/api/feedback/{id}/analysis` | 最新分析结果 |
| GET | `/api/feedback/{id}/analyses` | 历史分析记录 |
| GET | `/api/analyses/{analysis_id}` | 单条分析详情（含原始输出） |
| POST | `/api/analyses/{analysis_id}/review` | 人工审核（确认/修改/拒绝/标记复核） |

## 10. 模型配置状态

`GET /api/ai/config`

```json
{
  "configured": true,
  "source": "database",
  "provider": "openai_compat",
  "model": "deepseek-flash",
  "base_url": "https://api.deepseek.com",
  "api_key_masked": "sk-a***cdef",
  "has_api_key": true,
  "timeout_seconds": 60.0,
  "max_retries": 2,
  "batch_limit": 20,
  "is_mock": false,
  "storage": "dpapi",
  "env_configured": true,
  "db_config_id": 1,
  "updated_at": "2026-12-04T05:30:00Z",
  "last_test_ok": true,
  "last_test_message": "连接成功",
  "last_test_model": "deepseek-flash",
  "last_test_latency_ms": 812,
  "last_test_at": "2026-12-04T05:31:00Z",
  "last_test_stale": false
}
```

`source` 取值：`database`（网页保存，优先级最高）/ `environment`（环境变量）/ `mock`（`LLM_PROVIDER=mock`）/ `none`（未配置）。
`configured=false` 且 `source=none` 表示没有可用配置；`is_mock=true` 表示离线模拟模式。`api_key_masked` 只返回首尾片段，`storage` 为 `dpapi`（Windows DPAPI）或 `fernet`（跨平台回退），接口与页面绝不返回完整密钥。

## 10.1 保存网页配置

`PUT /api/ai/config`

```json
{
  "provider": "openai_compat",
  "base_url": "https://api.deepseek.com",
  "model": "deepseek-flash",
  "api_key": "sk-...",
  "timeout_seconds": 60,
  "max_retries": 2
}
```

- `api_key` 留空表示保持原有密钥；首次保存必须提供。
- 密钥由后端使用 Windows DPAPI（当前用户）加密后写入 `ai_provider_configs.encrypted_api_key`，数据库中不保存明文。
- 保存后立即生效，无需重启后端；后续分析自动使用新配置。
- 修改模型或 Base URL 后，`last_test_stale=true`，提示重新测试。
- 校验：Base URL 必须为 http(s)、超时 1–600 秒、重试 0–5 次；非法参数返回 `422 validation_error`。

## 10.2 清除网页配置

`DELETE /api/ai/config` → `200`，返回最新的配置状态。清除后按优先级回退到环境变量 / Mock 模式，不删除任何历史分析或聚类数据。

## 11. 测试模型连接

`POST /api/ai/test-connection`（只能由用户主动触发，不会在启动或定时任务中自动调用；只使用当前已保存配置，发送最小化请求）

```json
{ "ok": true, "message": "Mock 模式无需连接真实模型服务（结果为模拟数据）", "provider": "mock", "model": "mock-stage2", "latency_ms": 0, "error_code": null }
```

未配置时返回 `ok=false` 与 `error_code="llm_not_configured"`（HTTP 仍为 200，便于前端展示状态）。

## 11.1 分析结果中的 Token 与结束原因（Stage 3.6）

`/api/feedback/{id}/analysis`、`/api/feedback/{id}/analyses`、`/api/analyses/{id}` 与 `/api/analysis/runs/{id}` 中的分析对象新增：

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `prompt_tokens` | int/null | 模型返回的输入 Token |
| `completion_tokens` | int/null | 输出 Token |
| `total_tokens` | int/null | 合计 Token |
| `finish_reason` | string/null | `stop` / `length` / `content_filter` 等；`length` 会以 `llm_output_truncated` 失败，不保存为成功结果 |
| `feedback_nature` | string/null | Stage 3.7 任务性质：`product_feedback` / `repository_maintenance` / `documentation` / `internal_audit` / `support_question` / `unknown`；旧记录为 null |
| `feedback_type_label` | string | 产品问题类型的中文展示值 |
| `feedback_subtype_label` | string | 规范子类型的中文展示值（`workspace_root_validation` → `Agent 工作区根目录`） |
| `evidence_validation.quality` | object | Stage 3.7 证据质量：`verdict`（strong/weak/insufficient）、`acceptable_count`、`per_quote`、`requires_manual_review`；旧记录在读取时按同一规则派生，不改写数据库 |

Mock 模式也会返回可预期的估算 Token，便于自动化测试覆盖。

## 12. 单条分析

`POST /api/feedback/{feedback_id}/analyze` → `202`，返回任务详情（含进度字段）。

- `404 feedback_not_found`：反馈不存在
- `409 analysis_in_progress`：该反馈已有排队/运行中的任务，`details.feedback_ids` 列出冲突项
- `409 llm_not_configured`：未配置模型服务（Mock 模式不会触发）

任务在后台执行，前端轮询任务进度。

## 13. 批量分析

`POST /api/analysis/runs`

```json
{ "feedback_ids": [142, 143, 144] }
```

- 上限为 `ANALYSIS_BATCH_LIMIT`（默认 20），超出返回 `422 batch_too_large`（`details.limit` / `details.requested`）
- ID 会去重并保持顺序；不存在的 ID 返回 `404 feedback_not_found`（`details.missing_feedback_ids`）
- 任一反馈正在分析中返回 `409 analysis_in_progress`

## 14. 任务进度

`GET /api/analysis/runs/{run_id}`

```json
{
  "id": 30, "status": "completed", "mode": "batch",
  "total_count": 2, "completed_count": 2, "failed_count": 0,
  "provider": "mock", "model": "mock-stage2", "prompt_version": "stage2-v1",
  "started_at": "2026-12-03T21:23:06+08:00", "finished_at": "2026-12-03T21:23:06+08:00",
  "created_at": "2026-12-03T21:23:06+08:00", "progress": 1.0,
  "items": [
    { "id": 62, "feedback_id": 142, "issue_number": 960001, "title": "【S2】无法连接本地 Ollama 服务",
      "status": "success", "analysis_id": 62, "error_message": null, "attempts": 1,
      "created_at": "2026-12-03T21:23:06+08:00", "updated_at": "2026-12-03T21:23:06+08:00" }
  ]
}
```

`status`：`queued` / `running` / `completed` / `partial` / `failed` / `interrupted`。服务重启时，未完成任务会被标记为 `interrupted`，可重试。

## 15. 重试失败项

`POST /api/analysis/runs/{run_id}/retry` → `202`，会创建一个 `mode=retry` 的新任务，只包含原任务中失败的反馈；旧任务及其结果保持不变。无失败项返回 `409 nothing_to_retry`，仍在运行返回 `409 analysis_in_progress`。

## 16. 最新分析与历史

- `GET /api/feedback/{id}/analysis`：最新一条；不存在返回 `404 analysis_not_found`。响应为分析详情（`effective_result` 为人工修订后的结果，未修订时即 AI 结果）。
- `GET /api/feedback/{id}/analyses?limit=20`：`{"items": [...], "latest_id": 62}`，按时间倒序。
- `GET /api/analyses/{id}`：单条详情，额外包含 `raw_model_output`、`review_history`、`evidence_validation`。

`analysis_status`：`success` / `failed`；失败记录同样保留，并带有 `error_message`（如 `[llm_timeout] 模型响应超时`）。

## 17. 人工审核

`POST /api/analyses/{analysis_id}/review`

```json
{ "action": "modify", "reviewed_result": { "...": "完整的 AnalysisResult 结构" }, "note": "修正核心问题表述" }
```

| action | 说明 | 约束 |
| --- | --- | --- |
| `confirm` | 确认 AI 结果 | 仅 `analysis_status=success` |
| `modify` | 保存人工修订 | 需传完整 `reviewed_result`，后端重新做 Pydantic 校验与证据校验 |
| `reject` | 拒绝该分析 | 必须填写 `note` |
| `needs_recheck` | 标记为需要复核 | 可附 `note` |

审核会追加 `review_history` 记录（动作、前后状态、说明、时间），原始 `structured_result` 与 `raw_model_output` 不会被覆盖。失败状态的分析不能确认/修改，返回 `409 analysis_not_successful`。


## 18. 问题聚类（Stage 3）

聚类接口统一前缀 `/api/clusters`。相似度是文本算法分数，不是准确率；候选组默认 `proposed`，必须人工确认才成为 `confirmed`。

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| POST | `/clusters/runs` | 创建聚类任务（202），支持 `threshold`（0.30–0.95）、`min_cluster_size`、`archive_existing`、`idempotency_key` |
| GET | `/clusters/runs` | 最近聚类任务列表 |
| GET | `/clusters/runs/{id}` | 任务状态、进度、参数与诊断信息 |
| POST | `/clusters/runs/{id}/retry` | 重试失败 / 已完成任务（新建任务，不覆盖历史） |
| GET | `/clusters/stats` | 聚类统计（已确认、待审核、涉及 Issue、重复组、最近任务） |
| GET | `/clusters` | 候选列表：`status`、`search`、`feedback_type`、`min_similarity`、`sort`、分页 |
| GET | `/clusters/{id}` | 详情：成员、原文、问题单元、证据、相似点/差异点 |
| PATCH | `/clusters/{id}` | 修改名称 / 摘要 |
| POST | `/clusters/{id}/review` | 确认 `confirm` / 拒绝 `reject` / 归档 `archive` |
| POST | `/clusters/merge` | 合并：`{source_ids, target_id, reason}`，源组归档 |
| POST | `/clusters/{id}/split` | 拆分：`{membership_ids, name?, reason}`，生成新的 `proposed` 组 |
| POST | `/clusters/{id}/members` | 添加问题单元：`{feedback_id, analysis_id?, problem_unit_index?, relationship_type?}` |
| DELETE | `/clusters/{id}/members/{membership_id}` | 移除成员（软移除，保留记录） |
| POST | `/clusters/{id}/members/{membership_id}/move` | 移动到其他聚类：`{target_cluster_id}` |
| GET | `/clusters/{id}/events` | 操作历史（生成、改名、确认、拒绝、合并、拆分、移动、移除） |

创建任务示例：

```json
{ "threshold": 0.3, "min_cluster_size": 2, "idempotency_key": "nightly-2026-12-04" }
```

任务完成后 `parameters.diagnostics` 会记录：`units`、`candidate_pairs`、`duplicate_groups`、`skipped_transitive`、`skipped_entity_conflict`、`attached_to_duplicates`、`truncated`。

关键错误：

| code | HTTP | 场景 |
| --- | --- | --- |
| `cluster_run_in_progress` | 409 | 已有排队/运行中的聚类任务 |
| `cluster_run_not_retryable` | 409 | 任务仍在运行 |
| `cluster_not_found` | 404 | 聚类不存在 |
| `membership_conflict` | 409 | 同一问题单元已被其他已确认聚类占用 |
| `duplicate_membership` | 409 | 同一问题单元重复加入同一聚类 |
| `cluster_archived` | 409 | 已归档聚类不允许修改 |
| `invalid_relationship` | 422 | 关系类型不在枚举内 |

安全边界：聚类只引用 `feedback_id / analysis_id / problem_unit_index`，不修改 `feedback_items.body`，不覆盖 Stage 2 分析结果；合并 / 拆分 / 移动 / 移除都会写入 `cluster_review_events`。

## 19. 人工评测（Stage 3.9）

人工评测与 AI 分析完全分离：评测记录引用 `analysis_id`，但不会修改 `feedback_analyses`；同一 Issue 的不同分析版本可分别评价，历史修改写入 `evaluation_events`。

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/evaluations/stats` | 样本数、待审核 / 已审核 / 需复核 / Badcase、各维度人工通过率（含分子分母与 `sufficient`）、维度分布、Prompt 版本对比 |
| POST | `/evaluations/cases/sync` | 为所有已有成功分析的反馈建立评测样本（幂等），返回 `created` / `skipped` / `total_cases` |
| POST | `/evaluations/cases` | 为单个 `feedback_id` 建样本；无成功分析返回 422 `analysis_not_found` |
| GET | `/evaluations/cases` | 列表，支持 `status`、`issue_number`、`feedback_type`、`badcase=true/false`、`prompt_version`、`sort=updated_desc/updated_asc`、分页 |
| GET | `/evaluations/cases/{id}` | 详情：原始反馈、全部成功分析版本（新→旧）、新旧对比、最新人工评测、全部人工评测、事件历史 |
| PUT | `/evaluations/cases/{id}/evaluation` | 保存 / 修改人工结论（按 `case_id + analysis_id` upsert，revision+1） |
| GET | `/evaluations/cases/{id}/events` | 审核历史 |
| GET | `/evaluations/prompt-versions` | 可筛选的 Prompt 版本列表 |

保存请求示例：

```json
{
  "analysis_id": 307,
  "reviewer": "pm",
  "classification_verdict": "correct",
  "nature_verdict": "partially_correct",
  "nature_expected": "product_feedback",
  "subtype_verdict": "correct",
  "segmentation_verdict": "under_split",
  "evidence_verdict": "weak",
  "root_cause_verdict": "correct",
  "completeness_verdict": "partially_sufficient",
  "overall_verdict": "pass_with_issues",
  "reviewer_notes": "只保留一个需求单元，可能合并了两个独立问题",
  "is_badcase": true,
  "expected_revision": 1
}
```

- 判定枚举：分类 / 根因 `correct | partially_correct | incorrect | uncertain`；任务性质 `correct | partially_correct | incorrect | uncertain`；子类型 `correct | partially_correct | incorrect | unknown`；拆分 `correct | over_split | under_split | missed_problem | uncertain`；证据 `strong | weak | insufficient | uncertain`；完整度 `sufficient | partially_sufficient | insufficient`；总体 `pass | pass_with_issues | fail | needs_review`。
- 修改任务性质（`nature_expected` 与 AI 值不同）必须填写备注，否则 422 `review_note_required`。
- 并发修改通过 `expected_revision` 保护，版本不一致返回 409 `evaluation_conflict`（附当前 revision）。
- 统计口径：未保存人工结论的样本只进分母；已保存但分析版本落后（case 的 `latest_analysis_id` 与评测的 `analysis_id` 不一致）标记为 `needs_recheck`，不冒充当前版本的通过率。

关键错误：

| code | HTTP | 场景 |
| --- | --- | --- |
| `evaluation_case_not_found` | 404 | 样本不存在 |
| `analysis_not_found` | 404/422 | 分析不存在或不属于该样本 / 反馈尚无成功分析 |
| `analysis_not_successful` | 409 | 评价失败的分析记录 |
| `invalid_verdict` | 422 | 判定值不在枚举内（返回 allowed） |
| `review_note_required` | 422 | 修改任务性质未填备注 |
| `evaluation_conflict` | 409 | revision 不一致，需刷新后重试 |

## 20. 自动评测（Stage 3.10）

自动评测与人工评测、AI 分析三份数据独立存储。评测对象是「已有的一条成功分析」，不是 Issue；同一 Issue 的多个分析版本会分别产生结果。

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/auto-evaluations/stats` | 可评测分析数、已覆盖、失败、需复核、Badcase、Token / 平均耗时、八维分布、Prompt 版本对比、最近批次、评审模型说明 |
| POST | `/auto-evaluations/runs` | 创建批次；`analysis_ids` 省略表示全部成功分析；返回 202 + 批次详情（含逐条进度）；无模型 409 `llm_not_configured` |
| GET | `/auto-evaluations/runs?limit=` | 批次列表（含 Token、耗时、状态） |
| GET | `/auto-evaluations/runs/{id}` | 批次详情 + `items`（每条分析状态、八维结果、错误、token） |
| POST | `/auto-evaluations/runs/{id}/retry` | 仅重试失败项，生成 `mode=retry` 的新批次 |
| GET | `/auto-evaluations/analyses/{analysis_id}` | 该分析最新一次成功的自动评测 |
| GET | `/auto-evaluations/analyses/{analysis_id}/history` | 该分析的自动评测历史 |

自动评测结果字段（`dimensions`）：

```json
{
  "classification": {"verdict": "correct", "basis": "标题与正文都是功能请求", "confidence": "high", "evidence": ["..."]},
  "nature": {"verdict": "correct", "basis": "...", "confidence": "medium", "evidence": []},
  "subtype": {"verdict": "incorrect", "basis": "...", "confidence": "high", "evidence": []},
  "segmentation": {"verdict": "correct", "basis": "...", "confidence": "medium", "evidence": []},
  "evidence": {"verdict": "weak", "basis": "...", "confidence": "high", "evidence": []},
  "root_cause": {"verdict": "partially_correct", "basis": "...", "confidence": "medium", "evidence": []},
  "completeness": {"verdict": "partially_sufficient", "basis": "...", "confidence": "high", "evidence": []},
  "overall": {"verdict": "pass_with_issues", "basis": "...", "confidence": "high", "evidence": []}
}
```

- 判定枚举：分类 / 任务性质 / 子类型 / 根因 `correct | partially_correct | incorrect | uncertain`；拆分 `correct | over_split | under_split | missed_problem | uncertain`；证据 `strong | weak | insufficient`；完整度 `sufficient | partially_sufficient | insufficient`；总体 `pass | pass_with_issues | fail | needs_review`。
- `rule_findings` 保存规则层结果（引用逐字匹配、无效子类型、结构问题、性质冲突、低信息引用），规则只能下调、不能上调 LLM 判断。
- 同一批次内 `(run_id, analysis_id)` 唯一；幂等键重复提交返回同一个未完成批次；失败分析以 `status=skipped` 记录原因。
- 自动评测失败不写入人工评测；重试只针对失败项。

关键错误：

| code | HTTP | 场景 |
| --- | --- | --- |
| `auto_eval_in_progress` | 409 | 已有排队 / 运行中的批次 |
| `analysis_not_found` | 404 | analysis_ids 含不存在记录 |
| `no_analyses` | 422 | 没有任何成功分析可评测 |
| `llm_not_configured` | 409 | 未配置网页或环境变量模型 |
| `nothing_to_retry` | 409 | 批次没有失败项 |
| `auto_eval_not_found` | 404 | 批次 / 单条结果不存在 |


## 21. Stage 3.11 校准接口

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| POST | `/api/auto-evaluations/calibrations` | 运行离线校准；同 `method_version` 幂等（即使 `force=true` 也复用已有结果），仅新方法版本生成独立批次，返回 `{batch, reused}` |
| GET | `/api/auto-evaluations/calibrations/batches` | 校准批次历史：`{items, current_batch_id}`，含 `status_label`、`is_current`、`superseded_by_batch_id`、`result_count` |
| GET | `/api/auto-evaluations/calibrations/stats` | 批次计数、可评价分布、复核变化、八维分布、证据均值与 reason code 统计 |
| GET | `/api/auto-evaluations/calibrations/latest` | 最新批次 + 全部校准条目 |
| GET | `/api/auto-evaluations/results/{result_id}/calibration` | 单条 Stage 3.10 结果的校准；不存在返回 `calibration_not_found` |
| GET | `/api/auto-evaluations/analyses/{analysis_id}/calibration` | 按分析 ID 取最新校准 |

校准结果字段：`method_version`、`dimensions`（八维，含 `verdict`/`basis`/`confidence`/`reason_code`/`needs_human_review`）、`overall_verdict`、`evaluability`（`evaluable` / `partial` / `not_evaluable`）、`reason_codes`、`evidence_metrics`（`exact_match` / `support` / `coverage` / `low_information_quotes`）、`subtype_original` / `subtype_normalized` / `subtype_mapping_confidence`。

## 22. 产品洞察（Stage 4 · P4.1）

前缀 `/api/insights`。所有接口只读数据库快照，不会调用模型。

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| POST | `/api/insights/compute?force=false` | 基于现有分析重新生成洞察快照（本地算法，幂等） |
| GET | `/api/insights/overview` | 样本量、独立问题、聚类、主题、候选、证据有效率 |
| GET | `/api/insights/clusters` | 问题聚类（含成员、证据、置信度） |
| GET | `/api/insights/problems?tier=high` | 独立问题与优先级分档 |
| GET | `/api/insights/themes` | 主题分布 |
| GET | `/api/insights/relations` | 未合并的相似候选关系 |
| GET | `/api/insights/evidence` | 证据有效率统计 |
| GET | `/api/insights/report` | 报告正文（Markdown）与结构化摘要 |
| GET | `/api/insights/export/{json|markdown|clusters|themes}` | 导出 P4.1 产物 |

统计口径：唯一 Issue 去重；#19830 排除；不把评论数当用户数。

## 23. 可解释优先级（Stage 4 · P4.2）

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/insights/baseline` | 300 条全量基线（状态、月份、标签、分析覆盖率） |
| GET | `/api/insights/trends` | 49 条样本的月份 / 类型 / 模块趋势 |
| POST | `/api/insights/priorities/compute?force=false` | 重算优先级（幂等，本地算法） |
| GET | `/api/insights/priorities/summary` | 等级分布与维度均分 |
| GET | `/api/insights/priorities?level=P0` | 优先级列表（分页） |
| GET | `/api/insights/priorities/{issue_number}` | 单 Issue 评分依据，404 `priority_not_found` |
| GET | `/api/insights/narrative` | 报告叙述段落 |
| GET | `/api/insights/export/{priorities.csv|priorities.json|priority-report.md|baseline.json|narrative.json}` | 导出 P4.2 产物 |

评分：`severity*30 + scope*25 + frequency*20 + confidence*15 + workaround*10`；P0≥85、P1≥72、P2≥60、P3。缺失 Reach/Effort/商业影响不参与计算，响应中在 `missing_dimensions` 明确列出。


## 24. Final Fix（p4.2-v2）字段说明

`GET /api/insights/priorities` 与 `/priorities/{issue}` 新增：

- `priority_level_high`：按区间上限得到的可能等级；
- `priority_tentative`：区间跨越等级阈值时为 `true`；
- `score_low` / `score_high`：已知分与可能上限（缺失规避成本最多 +10）；
- `dimensions.*.value` 可为 `null`（缺失不计分，不伪造 0）。

`POST /api/insights/priorities/compute` 重算只重建优先级表，不删除历史洞察快照。导出 `GET /api/insights/export/priorities.csv|priorities.json|priority-report.md` 写入仓库 `artifacts/stage-4/p4.2/`。

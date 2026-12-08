# 测试报告

> 历史阶段说明：Stage 1/2 部分记录的是当时状态（真实 300 条 CSV 尚未导入）。后续阶段已完成导入与全量回归；历史数字保留，最新总数见 README 与 Final Fix 章节。（Stage 1 + Stage 2 + Stage 3 + Stage 3.5）

- 执行日期：2026-12-03（Stage 3 于 2026-12-04 追加）
- 环境：Windows + PowerShell/MSYS，Python 3.11.9，Node.js 26.13.1，npm 11.20.0，PostgreSQL 16-alpine（Docker，端口 5434），Playwright 1.65.2（本机 Chrome）
- 测试库：`feedback_intelligence_test`（每次运行动态重建并执行 Alembic 迁移）
- 数据隔离：自动化测试只使用 `900xxx` / `95xxxx` 编号的测试数据，验收前已清空，真实统计为 0

## 结果汇总

| 层级 | 命令 | 用例数 | 通过 | 失败 | 跳过 | 耗时 |
| --- | --- | --- | --- | --- | --- | --- |
| 后端 API / 数据层 | `python -m pytest -q` | 37 | 37 | 0 | 0 | 5.96s |
| 前端单元测试 | `npm test`（vitest） | 14 | 14 | 0 | 0 | 2.05s |
| 端到端（真实浏览器） | `npx playwright test` | 5 | 5 | 0 | 0 | 5.2s |
| **Stage 1 合计** | | **56** | **56** | **0** | **0** | |
| 后端（Stage 2 新增） | `python -m pytest -q` | 47 | 47 | 0 | 0 | 含于上行 84 用例 |
| 前端单元（Stage 2 新增） | `npm test` | 11 | 11 | 0 | 0 | 含于 25 用例 |
| 端到端（Stage 2 新增） | `npx playwright test` | 6 | 6 | 0 | 0 | 含于 11 场景 |
| 后端（Stage 3 新增） | `python -m pytest -q` | 38 | 38 | 0 | 0 | 含于 122 用例 |
| 前端单元（Stage 3 新增） | `npm test` | 0 | 0 | 0 | 0 | 复用 Stage 2 工具函数测试 |
| 端到端（Stage 3 新增） | `npx playwright test` | 5 | 5 | 0 | 0 | 含于 16 场景 |
| **全量合计（Stage 1–3）** | | **163** | **163** | **0** | **0** | |

## Stage 3 测试说明

- 后端 122 用例：37（Stage 1）+ 47（Stage 2）+ 38（Stage 3）。Stage 3 包含 `tests/test_clustering_algorithm.py`（18）与 `tests/test_clusters_api.py`（20），覆盖重复检测、中文/英文/混合相似、实体冲突、传递性拦截、阈值边界、空数据集、问题单元级成员、确认/拒绝/合并/拆分/移动/历史与幂等。
- 端到端 16 场景：Stage 1（5）+ Stage 2（6）+ Stage 3（5）。Stage 3 用例在 `beforeAll` 中导入 `e2e/fixtures/e2e-stage3.csv`、执行 Mock 分析并运行聚类，覆盖总览、候选列表、详情、改名/拆分/合并、确认/拒绝与历史。
- `playwright.config.ts` 的 `globalSetup` 会调用 `backend/scripts/clean_test_data.py --e2e-reset`，清理 `900xxx` 以上的测试反馈与分析、聚类记录，保证全量运行可重复；检测到真实反馈（< 900000）时会拒绝执行。
- 算法验证使用带已知关系的测试样本（完全重复、同义改写、实体冲突、多问题、缺少分析），未宣称真实数据准确率；相似度仅作为候选排序依据。

> Stage 2 全量实测：后端 `pytest -q` → **84 passed in 10.25s**；前端 `npm test` → **25 passed**；Playwright → **11 passed (13.9s)**。

## 后端测试（37）

### tests/test_health.py（5）

- `test_health_ok`：`/api/health` 返回 `status=ok`、`database=up`
- `test_openapi_docs_available`：OpenAPI JSON 可访问且包含全部路由
- `test_not_found_error_shape`：404 使用统一错误结构
- `test_validation_error_shape`：非法参数返回 `validation_error`
- `test_import_health`：导入模块自检

### tests/test_import.py（18）

- 正常导入：预览字段识别、`can_commit`、提交后 `imported_count`
- 原文保留：`body` 与 `raw_payload` 与 CSV 行逐字段一致
- 幂等：同一文件二次导入 → `imported=0`、`duplicate_in_database>0`
- 文件内重复：仅导入第一条，后续标记 duplicate
- 异常行：缺少 Issue 编号 → 预览进入 `errors`；`skip_invalid=false` 返回 409 `invalid_rows_present`
- 缺必需列：返回 422 `missing_required_columns`
- 编码：UTF-8 无 BOM、UTF-8 BOM、GB18030 中文均正确解析
- 英文表头别名：`Number/Title/Body/State/Labels/Comments/Created` 全部识别
- 超长正文：25 万字符预览/入库不崩溃，超上限截断并告警，`raw_payload` 保留原文
- 日期：Excel 序列号转换为正确日期
- 空正文 / 空标签 / 空评论数：按约定归一（`null` / `[]` / `0`）
- 未知表头：进入 `unknown_headers` 但不阻断导入
- 非 CSV 文件：415 `unsupported_file_type`
- 空文件：422 `empty_file`
- 过期预览：410 `preview_expired`
- 批次记录：成功批次 `status=completed`、计数与响应一致
- 阻断式导入：`skip_invalid=false` 时 409、`skip_duplicates=false` 时 409，且不产生批次数据

### tests/test_feedback.py（10）

- 空库统计：全部为 0、`has_data=false`
- 有数据统计：总数、开放/关闭、来源分布、最近导入、最近反馈
- 分页：`total`、`total_pages`、跨页不重复
- 标题搜索 / 正文搜索 / 关键字搜索
- 状态筛选、来源筛选、标签 any / all 筛选
- 分面统计与 `applied_filters` 回显
- 详情字段完整（含 `raw_payload`、`import_batch_id`）
- 详情 404 `feedback_not_found`
- 评论数排序 `sort=comments_desc`
- 数据库持久化：新连接仍能读到已提交数据

### tests/test_migrations.py（4）

- `alembic_version` 位于 `0001_initial`
- `feedback_items` / `import_batches` 表存在
- `pg_trgm` 扩展与 trigram / GIN 索引存在
- `issue_key` 唯一约束生效（重复插入抛 `IntegrityError`）

## 前端单元测试（14）

`frontend/lib/format.test.ts`（7）：日期中文格式、空值占位、数字千分位、文件大小、状态中文映射、状态徽章样式、批次状态映射。

`frontend/lib/api.test.ts`（7）：查询串序列化（含中文）、空值过滤、`ApiRequestError` 字段、`safeRequest` 成功/API 错误/未知错误包装。

## 端到端测试（5，真实浏览器 + 真实后端 + 真实 PostgreSQL）

`frontend/e2e/stage1.spec.ts`（fixture：`frontend/e2e/fixtures/e2e-feedback.csv`，10 行，含中文/英文/异常行/重复行）：

1. **页面加载与导航切换**：总览 → 用户反馈 → 数据导入 → 设置 → 总览，标题与 URL 均正确。
2. **CSV 上传 → 预览 → 确认导入 → 结果展示**：上传后显示编码 `utf-8-sig`、分隔符、校验和、10 行中可导入 8 / 重复 1 / 异常 1，异常行提示"第 6 行 缺少 Issue 编号"；确认后显示"新增 8 条，跳过 1 条，失败 1 条"，批次记录出现在页面。
3. **反馈列表筛选与详情展示**：列表显示 8 条；标题搜索 `Ollama` 后仅剩 1 条且 URL 带 `title=Ollama`；进入详情可见原始正文、GitHub 原始链接、`#950001`、作者、标签。
4. **重复导入识别**：再次上传同一文件，预览标记全部为重复，确认按钮禁用并提示"数据库中已存在该 Issue，将跳过"。
5. **404**：`/feedback/99999999` 返回 HTTP 404 并显示"页面或反馈不存在"。

## 集成链路验证

真实执行路径（非模拟）：

```
浏览器选择 CSV
  → POST /api/import/preview（FastAPI 解析 pandas/csv，识别编码与表头）
  → PostgreSQL 查询已有 issue_key 标记重复
  → 暂存 .staging/<id>.csv（返回 preview_id + checksum）
  → 浏览器点击确认
  → POST /api/import/commit（校验 checksum → 单事务写 feedback_items + import_batches）
  → 浏览器展示导入结果与批次
  → /feedback 列表与 /feedback/{id} 详情读取 PostgreSQL 真实数据
```

验证证据：

- API：导入后 `GET /api/feedback?page_size=1` 返回 `pagination.total=8`，`GET /api/stats/overview` 返回 `total_feedback=8`。
- 数据库：`SELECT count(*) FROM feedback_items` = 8，`import_batches` 新增 1 条 `status=completed`。
- 界面：截图保存在原项目 `artifacts/stage-1/`（未随发布副本提供）。

## 测试中发现并修复的问题

| # | 问题 | 修复 |
| --- | --- | --- |
| 1 | 标签分面 SQL 使用 `jsonb_array_elements_text(...)` 于聚合上下文，抛 `IndexError: tuple index out of range` | 显式 `label_expr` + `group_by` + `func.count()` |
| 2 | 统计接口对 set-returning 函数聚合报错 | 改为原生 SQL `count(DISTINCT label)` |
| 3 | 超长正文触发 Python csv 字段上限（131072），错误被 `gb18030` 解码异常掩盖 | `csv.field_size_limit` + 保留首个解析错误 + 取列数最多的解析结果 |
| 4 | Next.js 15.1.6 被 npm 标记 CVE-2025-66478 | 升级到 15.5.29 并重新构建 |
| 5 | `@playwright/test` 1.49 与 Next 15.5 peer 冲突 | 升级到 1.65.2 |
| 6 | Playwright strict mode：导航链接与空状态 CTA 同名 | 选择器限定在 `navigation[aria-label=主导航]` 内 |
| 7 | E2E 断言错误行号写成"第 2 行"，实际异常在第 6 行 | 修正断言并展开告警折叠区 |
| 8 | 导入结果断言"跳过 2 条"，实际语义为跳过 1 条（重复）+ 失败 1 条（异常） | 统一计数口径，修正断言 |

## 已知限制

- 真实 300 条 CSV 当时未导入（后续阶段已完成）（外部阻塞，见验收报告），因此未对真实数据规模做性能验证。
- 评论正文未接入，仅保存评论数量。
- 无用户体系 / 权限控制（Stage 1 定位为本地单用户工具）。
- 仅支持 CSV 文件导入，未接入 GitHub API 增量同步。
- 导入并发场景依赖数据库唯一约束兜底，未做分布式锁。


---

# Stage 2 测试报告（AI 分析引擎）

- 执行日期：2026-12-03（Stage 3 于 2026-12-04 追加）
- 模型：`LLM_PROVIDER=mock`（MockProvider），**未调用真实模型**（环境无密钥）
- 数据库：同一独立 PostgreSQL，迁移至 `0002_stage2_analysis`

## 结果汇总

| 层级 | 用例数 | 通过 | 失败 | 说明 |
| --- | --- | --- | --- | --- |
| `tests/test_llm_provider.py` | 13 | 13 | 0 | 结构化输出、非法 JSON、缺字段、超时、HTTP 错误、无密钥、重试、Provider 替换 |
| `tests/test_evidence.py` | 8 | 8 | 0 | 准确引用、不存在、被改写、空白容忍、混合、证据不足、空正文 |
| `tests/test_analysis_logic.py` | 10 | 10 | 0 | Bug / 功能需求分类、多问题拆分、单一问题、环境缺失、根因区分 |
| `tests/test_analysis_api.py` | 15 | 15 | 0 | 单条、批量、限额、重复点击、失败、重试、审核、筛选、统计、错误结构 |
| `tests/test_migrations.py`（更新） | 4 | 4 | 0 | 迁移到 0002、重复执行、新表/索引存在 |
| Stage 1 回归 | 37 | 37 | 0 | 全部保持通过 |
| 前端单元（`analysis-format.test.ts` 等） | 25 | 25 | 0 | 格式化、API 客户端、既有 14 项 |
| Playwright | 11 | 11 | 0 | Stage 1 5 项 + Stage 2 6 项 |

## Stage 2 覆盖要点

- **Provider 层**：`MockTransport` 校验请求头与 JSON 模式；503 两次后成功验证指数退避；`401` 不重试且错误信息已脱敏；空密钥抛 `LLMNotConfigured`；`build_provider` 可在 mock / openai_compat / 未配置之间切换。
- **证据校验**：逐条判断 `quote in body`（仅容忍连续空白差异）；被改写、拼接、空正文的引用均判定无效；`partial` / `invalid` / `insufficient` 状态正确。
- **分析逻辑**：`另外` 触发多问题拆分；空正文返回 `insufficient_evidence` 且不产生引用；环境信息未提及字段保持 `null`；根因中 `confirmed_fact` 与 `hypothesis` 分列。
- **任务与并发**：同一反馈重复触发返回 `409 analysis_in_progress`；批量上限 20；失败项重试生成新任务且旧结果保留；服务重启中断标记。
- **审核**：确认 / 修改 / 拒绝 / 标记复核四条路径；修改后 `structured_result` 不变、`reviewed_result` 生效；拒绝必须填写原因。
- **数据安全**：每次分析后原 `feedback_items.body` 逐字节一致；失败分析不删除旧成功记录。

## 前端与集成验证

`e2e/stage2.spec.ts` 在真实 Chrome + FastAPI + PostgreSQL 上执行：设置页显示 Mock 状态并测试连接 → 勾选 2 条批量分析并等待进度完成 → 打开分析详情确认分类/问题拆分/证据 → 修改核心问题并保存 → 按分析状态筛选 → 单条分析 → 再次分析后历史保留 2 条。

截图保存在原项目 `artifacts/stage-2/`（测试数据均带 `【S2】` / `s2_user` 标记，验收后已清理；截图未随发布副本提供）。

## 测试中发现并修复的问题（Stage 2）

| # | 问题 | 修复 |
| --- | --- | --- |
| 1 | MockProvider 在正文为空时引用了标题，导致"空正文证据不足"用例失败 | 仅从 `body` 拆句，空正文不产生引用 |
| 2 | 分析面板在任务完成并刷新后把结果置空 | `result = busy ? null : latest` |
| 3 | 列表 AI 状态列过窄导致徽章换行 | 调整列宽 |
| 4 | 设置页 Mock 模式显示"已配置模型服务"易误解 | 改为"Mock 模拟模式（未连接真实模型）"并补充说明 |
| 5 | 截图脚本用 `networkidle` 判断客户端跳转，偶发截到旧页面 | 改为 `waitForURL` + 目标元素等待 |

## 已知限制（Stage 2）

- 未执行真实模型调用：环境无任何 `LLM_API_KEY`，所有分析结果来自 MockProvider 并在界面/数据库标注。
- 后台任务使用 FastAPI `BackgroundTasks`，适合单实例、≤20 条的批量；不支持多副本或断点续跑（中断任务需手动重试）。
- 未做跨 Issue 聚类与产品洞察（Stage 3 / 4）。
- 证据校验为严格子串匹配，模型若做轻微标点改写会被判为无效（设计上宁可漏报，避免伪造原文）。


---

# Stage 3.5 测试报告（网页化模型配置）

- 执行日期：2026-12-04
- 环境：真实 Chrome + FastAPI（`LLM_PROVIDER=mock` 作为回退）+ 独立 PostgreSQL 5434
- 真实数据：300 条 Cherry Studio Issues 在测试前后均为 300 条，未被清空或重新导入

## 结果汇总

| 层级 | 用例数 | 通过 | 失败 | 说明 |
| --- | --- | --- | --- | --- |
| `tests/test_ai_config.py` | 14 | 14 | 0 | 保存/读取/加密/掩码/更新/清除/优先级/动态切换/连接测试/脱敏/校验/分析使用 DB 配置 |
| 后端回归（Stage 1–3） | 127 | 127 | 0 | 未删除或修改既有断言 |
| 后端合计 | 141 | 141 | 0 | `pytest -q` 23.17s |
| 前端单元（vitest） | 25 | 25 | 0 | 既有格式化与 API 客户端用例 |
| Playwright（`stage3.5.spec.ts`） | 5 | 5 | 0 | 预设、保存、刷新持久化、连接失败脱敏、修改后待重新验证、清除回退 |
| Playwright 全量（Stage 1–3.5） | 21 | 21 | 0 | 40.7s，串行执行 |

## 覆盖要点

- **密钥安全**：保存后数据库只含 `dpapi:` 密文与掩码；`GET /api/ai/config` 不含明文；页面 DOM、`localStorage`、`sessionStorage` 均不含密钥（E2E 断言）。
- **DPAPI 往返**：`encrypt_secret` / `decrypt_secret` 在当前 Windows 用户下可逆；掩码形如 `sk-r***1234`。
- **动态生效**：`resolve_effective_config` 每次分析重新读库；`test_provider_switch_without_restart` 与 `test_analysis_uses_saved_db_config` 验证保存后新 Provider 立即生效。
- **优先级**：数据库配置 > 环境变量 > Mock / 未配置；`clear` 后回退 Mock。
- **持久化**：手工验证「保存配置 → 重启后端 → 配置仍在且 `/api/ai/config` 返回 `source=database`、掩码不变」。
- **连接测试**：使用当前已保存配置发送最小化请求；失败返回脱敏消息与 `llm_http_error`，不泄露密钥；修改模型后 `last_test_stale=true`。
- **数据保护**：测试使用 `e2e` / `950xxx` / `96xxxx` 标记数据，globalSetup 在测试前清理；测试后再次清理，真实数据恢复为 300 条、1 个导入批次、0 个测试分析任务。

## 测试中发现并修复的问题（Stage 3.5）

| # | 问题 | 修复 |
| --- | --- | --- |
| 1 | 修改模型后保存直接把上次测试结果清空，页面无法提示「待重新验证」 | 保留上次测试记录与旧指纹，由 `last_test_stale` 标记失效 |
| 2 | Mock 模式下「测试连接」按钮被禁用，Stage 2 回归用例失败 | 按钮仅在完全未配置时禁用，Mock 仍可测试 |
| 3 | Stage 3 用例依赖算法稳定生成 2 个候选，数据修复后阈值边界导致偶发只有 1 个 | E2E 使用 0.25 阈值，并在不足 2 个时通过拆分准备目标聚类 |
| 4 | fullPage 截图中固定侧边栏错位 | 截图前注入 `aside{position:absolute}` |

## 已知限制（Stage 3.5）

- 本机没有可用的真实 DeepSeek API Key，**未执行真实模型的成功连接测试**；已验证保存、加密、脱敏、失败路径与动态切换，真实成功路径需用户填入自己的 Key 后点击「测试连接」。
- 密钥绑定当前 Windows 用户：换用户或重装系统后 DPAPI 密文不可解密，需要重新填写。
- 配置为单行启用记录，未实现多配置切换与审计日志。

## Stage 3.6 真实模型实验（2026-12-04）

| 项目 | 通过 | 失败 | 说明 |
| --- | --- | --- | --- |
| 后端全量 | 142 | 0 | 新增 `test_openai_compatible_truncated_output_raises`，并把 usage/finish_reason 断言加入既有用例 |
| 前端单元（vitest） | 25 | 0 | 未删除旧断言 |
| Playwright 全量（Stage 1–3.5） | 21 | 0 | 33–35s；必须在独立测试库上运行 |

### 真实模型结果（DeepSeek `deepseek-flash`）

- 12/12 成功，Schema 12/12 通过，证据校验 12/12 `valid`。
- 12 条成功分析合计 57,322 tokens，平均耗时 17.4s（区间 5.6s–24.7s），`finish_reason` 均为 `stop`。
- 失败尝试 3 次均为实现问题（`NameError`、`TypeError`、`max_tokens=3000` 导致 `length` 截断），不是模型质量问题；截断结果未被保存为成功。
- 样本：25919、19816、19865、19862、19891、19899、19847、19842、19859、19827、19877、19830。
- 人工评测：3 个 Badcase（子类型英文 slug、低价值证据片段、任务型 Issue 归类存疑），详见原项目 `artifacts/stage-3.6/quality-evaluation.json`（未随发布副本提供）。
- 聚类：17 个真实问题单元，阈值 0.30/0.25/0.20 均 0 候选，最大两两余弦 0.075；无自动确认。

### E2E 隔离要求（事故后加固）

Stage 3.6 回归时发现旧 E2E 直接跑在真实库上：Stage 3.5 的「清除配置」用例删除了用户已保存的真实模型配置行（DPAPI 密文随之丢失）。数据本身未受损（300 条 Issue、12 条真实分析、6 个分析任务均保留）。加固措施：

1. `e2e/global-setup.ts` 启动前请求 `/api/stats/overview` 与 `/api/ai/config`，若发现真实数据（`total_feedback > 0`）或 `source=database`，直接拒绝运行并提示切到 `feedback_intelligence_test`。
2. 本次全量 E2E 通过是后端以 `DATABASE_URL=...feedback_intelligence_test` 独立启动后完成的；结束后恢复真实库后端。
3. 后续自动化测试不得在真实库上执行。

### 已知限制（Stage 3.6）

- 仅评测 12 条，不代表 300 条整体准确率，也不应作为模型质量结论。
- 12 条为刻意分层样本，多样性高，聚类未产生候选；这不等于算法无效。
- 真实 Key 在本轮 E2E 事故中丢失，需要用户在 Settings 页重新填写后「测试连接」。

## Stage 3.7 AI 分析质量优化

### 数据核查（只读）

| 项目 | 实际值 |
| --- | --- |
| 真实 Issue | 300（批次 #54，300 成功 / 0 跳过 / 0 失败） |
| 分析记录 | 13 条：12 成功（282–292、294）+ 1 失败（293，`llm_output_truncated`） |
| 分析任务 | 82/83/84 失败（实现错误，无记录）、85 完成、86 部分（10 成功 + 1 截断）、87 完成（重试成功） |
| Token | 57,322 = 12 条成功分析的 prompt 15,934 + completion 41,388；失败记录 token 为空 |
| 证据 | 74 条引用，74 条逐字匹配（Stage 3.6 报告的 73 为人工计数误差） |
| 聚类 | 6 个任务，0 个聚类组；真实 12 条样本在 0.30/0.25/0.20 下均 0 候选 |

### 新增自动化测试

- `tests/test_taxonomy.py`（类型 / 性质 / 子类型词典 / 中英混合 / 未知值）。
- `tests/test_evidence_quality.py`（完整引用、版本号、系统名、泛化表达、无关引用、部分支撑、启发式标注）。
- `tests/test_taxonomy_history.py`（旧记录可读、新结果保存性质、历史不被覆盖、人工修订保留原结果）。
- 前端 `lib/analysis-format.test.ts` 新增 3 个用例（性质、证据质量、颜色语义）。

### 结果

- 后端：**189 passed**（142 + 47）。
- 前端单元：**28 passed**（25 + 3）。
- Playwright：**21 passed**（在独立测试库 `feedback_intelligence_test` 上运行；真实库 300 条数据与 12 条分析未被触碰）。
- TypeScript 检查与 `next build`：通过。

### 三个 Badcase 的处理

| Issue | 处理 | 是否经真实模型复验 |
| --- | --- | --- |
| #19830 内部审计被归为功能需求 | 新增 `feedback_nature` 维度与 Prompt 规则；离线规则识别为 `internal_audit`；旧记录保持 null 不篡改 | 否（本阶段禁止新增真实调用） |
| #19862 英文 slug | 受控子类型词典 + Schema 校验 + Prompt 约束 + 前端中文标签；`workspace_root_validation` → `agent_workspace_root` | 否 |
| #19899 低信息引用 | 证据质量规则标记 `weak` / `requires_manual_review`，引用保留不删除 | 否（规则作用于已存结果） |

### 已知限制（Stage 3.7）

- 新版 Prompt/Schema 尚未用真实 DeepSeek 调用验证；离线评测只使用已保存的 12 条结果。
- 证据相关性是词面启发式，可能把语义相关但用词不同的引用判为偏弱，因此明确标注「需要人工复核」。
- 人工评测集中仅 #19830、#19862 有明确人工确认标签，其余保持 `pending_review`，没有伪造 Ground Truth。

## Stage 3.9 人工评测工作台（2026-12-06）

### 自动化结果

| 套件 | 数量 | 说明 |
| --- | --- | --- |
| 后端 pytest | **202 passed** | 189（Stage 1–3.7）+ 13 人工评测用例 |
| 前端 vitest | **28 passed** | 与本阶段前一致，未新增纯函数逻辑 |
| Playwright | **26 passed** | 21（Stage 1–3.5）+ 5（Stage 3.9，独立测试库） |
| TypeScript / `next build` | 通过 | 新增路由 `/evaluations`、`/evaluations/[id]` |

### Stage 3.9 后端覆盖（13 用例）

- 样本同步幂等（重复执行不新增）；单个建样本要求成功分析（422 `analysis_not_found`）；同一 `feedback_id` 唯一。
- 详情返回完整原始正文、全部分析版本（新→旧）、对比、人工结论与事件；单版本不生成对比。
- 未保存人工结论时 `reviewed=0`、rates 分母为 0 且 `sufficient=false`；保存后进入已审核并计入分子。
- 修改结论 revision +1，事件新增 `evaluation_updated`，`before_state` / `after_state` 保留；过期 `expected_revision` 返回 409。
- 修改任务性质未填备注返回 422；评价失败分析返回 409；跨样本分析返回 404。
- 新分析出现后旧结论使样本变为 `needs_recheck`，不冒充当前版本通过率。
- `badcase` / `status` / `issue_number` / `prompt_version` 筛选与 404 错误形状。

### 前端 / E2E 覆盖（5 场景）

- 总览统计与列表真实样本；详情展示原始反馈、AI 分析结果、单版本不显示虚假对比。
- 保存人工评测 → 状态已审核 → 刷新后仍存在；修改后 revision 2 且审核历史出现「修改人工评测」。
- 统计只计已审核样本（样本不足显示数据不足）；Badcase 筛选生效。

### 数据保护核验

- Stage 3.9 不调用真实模型；E2E 全程在 `feedback_intelligence_test` 上运行，`globalSetup` 读取 `/api/health.database_name`，非测试库直接拒绝。
- 真实库：300 条 Issue、17 条分析（含失败 #293）、10 个任务、1 条 DPAPI 模型配置、12 个评测样本（全部 `pending_review`，未预填结论）保持不变。
- 数据库迁移 `0007_evaluations` 为增量迁移，可 downgrade；未清空、未重导入。

### 已知限制

- 真实库 12 个样本尚未人工填写结论，因此页面通过率显示「数据不足」，这是预期状态而非缺陷。
- 证据「相关性」仍是词面启发式，人工评测页将其与逐字匹配、信息量并列展示，最终结论由人填写。

## Stage 3.10 自动评测（2026-12-06）

### 自动化结果

| 套件 | 结果 | 说明 |
| --- | --- | --- |
| 后端 pytest | **214 passed** | 新增 `tests/test_auto_evaluation.py` 12 项：规则层、规则下调、成功批次、跳过失败分析、非法评审输出、重试、幂等、人工/分析不被修改、统计、最新/历史、API 422/404 |
| 前端 vitest | **28 passed** | 未新增纯函数单测；维度/判定标签复用 Stage 3.9 的 `evaluation-format` |
| Playwright | **29 passed** | 新增 3 个 Stage 3.10 场景（总览手动触发 + 进度、详情八维 + 规则层、自动/人工分区）；使用独立测试库，`/api/health.database_name` 不是 `feedback_intelligence_test` 直接拒绝 |
| TypeScript / Next build | 通过 | `tsc --noEmit` 无错误，生产构建成功 |

### 真实批次

| 批次 | 目标 | 成功 | 失败 | 跳过 | Token | 耗时 |
| --- | --- | --- | --- | --- | --- | --- |
| #1 | 17（16 成功分析 + #293 失败分析） | 13 | 3（`llm_output_truncated`） | 1（#293） | 100,453 | 442s |
| #2（retry） | 3 | 3 | 0 | 0 | 19,294 | 59.7s |

最终 16/16 成功分析均有自动评测结果；#293 以 `skipped` 记录「分析状态为 failed，不参与自动评测」。16 条合计 119,747 tokens，平均 23.9s。

### 质量口径与限制

- 八维分布：分类正确 14 / 部分正确 2；任务性质正确 4 / 部分正确 2 / 错误 9 / 不确定 1（多数旧版分析没有 `feedback_nature`，评审模型按「未判断」判错，属于口径差异而非新分析质量退化）；子类型正确 2 / 部分正确 4 / 错误 9 / 不确定 1；问题拆分正确 16；证据 strong 14 / weak 2；根因正确 3 / 部分正确 13；完整度充分 9 / 部分充分 7；总体全部 `pass_with_issues`。
- 建议人工复核 13 条，Badcase 1 条；这些是评审模型的判断，不是人工 Ground Truth。
- 与人工评测对照：仅 1 条人工记录（#282，overall pass_with_issues、evidence weak），自动结果同向；样本量不足以计算一致率。
- 已知限制：评审模型与被评测模型同源；规则层只做逐字/结构检查；`relevance_auto` 是词面启发式；不能把通过率表述为准确率。
- 数据保护：自动评测不写 `human_evaluations`、不修改 `feedback_analyses`；真实库 300 条反馈、17 条分析（含 #293 失败）、12 个评测样本、1 条人工评测、1 条 DeepSeek 配置均保留。


## Stage 3.11 自动评测校准（2026-12-06）

| 套件 | 结果 |
| --- | --- |
| 后端 pytest | **238 passed**（Stage 3.11 新增 15 个校准用例；Stage 3.11-D 新增 9 个生命周期 / 复核用例：同版本幂等、新版本独立、孤儿重建、失败批次标记、两个核心 partial 触发复核、一个不触发、人工评测不变、统计只用当前批次、API 批次历史） |
| 前端 vitest | **30 passed**（新增 not_evaluable / partially_correct 标签用例） |
| Playwright | **29 passed**（Stage 1–3.10 全量回归，独立测试库 `feedback_intelligence_test`，拒绝真实库） |
| TypeScript / next build | 通过 |

数据保护：迁移前后均为 300 条 Issue、17 条分析（16 成功 + #293 失败）、12 个评测样本、1 条人工评测、2 个自动评测批次、20 条自动评测结果（16 成功 / 3 历史失败 / 1 跳过）、1 条 DPAPI 模型配置；新增 4 个校准批次（同一 `stage3.11-v1` 方法版本的重复演练，最终以批次 #4 为准）与 16 条校准结果。真实模型调用次数：**0**。

已知限制：证据 `support` 与 `coverage` 为规则启发式，不等同人工语义判断；`legacy` 样本 12 条的 `nature` 不可评价，因此分类体系对比只在 4 条新版样本上有效。

### Stage 3.11-D 生命周期与复核收尾（2026-12-07）

- 迁移 `0010_calibration_lifecycle`（先备份并验证可恢复）：批次 1–3 标记 `superseded_by_batch_id=4`，保留原执行计数；批次 4 为当前有效批次（16 条结果）。
- `force` 重建行为修复：同版本有结果时直接复用，不再把结果转到新批次；新方法版本才会生成独立批次并替代旧批次。
- 复核规则新增 `core_partial_count >= 2`：批次 4 复核数 10 → 12，仅 #294、#306 由否变是；#285、#287 原本已因其他规则复核，现同时带 `multiple_core_partials`。脚本断言四维结论与总体评价完全不变（独立比对 0 差异）。
- 数据前后核验：300 Issue / 17 分析 / 12 样本 / 1 人工评测 / 2 自动评测批次 / 20 结果 / 1 模型配置 / 16 当前校准结果 / 4 校准批次，均未减少；真实模型调用 0 次。
- 全量：pytest 238、vitest 30、Playwright 29（独立测试库）、tsc 与 next build 通过。

## Stage 4 产品洞察与优先级（2026-12-07）

| 套件 | 结果 |
| --- | --- |
| 后端 pytest | **266 passed**（P4.1 新增 14，P4.2 新增 11；含迁移 head 0012） |
| 前端 vitest | **30 passed** |
| Playwright | **29 passed**（独立测试库 `feedback_intelligence_test`，重跑前重建并迁移） |
| TypeScript / build | `tsc --noEmit` 通过；`next build` 通过 |

新增覆盖：49 样本读取、#19830 排除、旧版本分析不重复统计、Issue/analysis 关联、聚类不重复计数、低置信度不合并、无效引用不计证据、#23179/#25897 历史无效引用识别、评分确定性与缺失维度、重复计算幂等、页面不调用模型、历史数据与配置不受影响。

数据保护核验（P4.2 完成后）：feedback_items 300、feedback_analyses 64（62 成功）、evaluation_cases 12、human_evaluations 1、auto_evaluation_runs 4、auto_evaluation_results 68、auto_calibration_batches 5、auto_evaluation_calibrations 78、impact_observations 49、priority_assessments 49、ai_provider_configs 1、alembic `0012_priorities`。

真实模型调用：**0 次**，新增 Token 0，成本 ¥0。


## Final Fix（2026-12-07）

- 后端 pytest：**274 passed**（新增/更新 17 个 priority 用例：区间、暂定、覆盖系数、唯一 Issue 频次、确定性排序）。
- 前端 vitest：**30 passed**；Playwright（独立测试库）：**29 passed**。
- TypeScript 检查、Next.js 生产构建通过。
- 数据核验：300 条 Issue、64 条分析、12 个评测样本、1 条人工评测、68 条自动评测、5 个校准批次、1 个模型配置均未变；洞察快照 7→8→9 保留；优先级 49 条（P0 0 / P1 15 / P2 12 / P3 22，27 条暂定）。
- 导出核对：运行期导出的 `artifacts/stage-4/p4.2/priorities.csv` 49 行，字段与数据库一致（发布副本不含历史导出）。

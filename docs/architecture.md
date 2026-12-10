# 技术架构说明

## 总览

```
┌──────────────────────────── Browser ────────────────────────────┐
│  Next.js 15 App Router (React 19 + Tailwind)   http://127.0.0.1:3202
│  ├── Server Components：总览 / 列表 / 详情（服务端直连后端，无浏览器 CORS）
│  ├── Client Components：导入向导、筛选器（调用同源 /api/* rewrite）
│  └── middleware 无；认证无（内网单用户工具，Stage 1 范围外）
└───────────────────────────────┬──────────────────────────────────┘
                                │  /api/*  rewrite（next.config.mjs）
                                ▼
┌──────────────────────────── FastAPI ─────────────────────────────┐
│  http://127.0.0.1:8103/api                                       │
│  ├── app/api/health.py      健康检查                              │
│  ├── app/api/stats.py       统计聚合                              │
│  ├── app/api/feedback.py    列表 / 筛选 / 分面 / 详情              │
│  ├── app/api/imports.py     预览 / 提交 / 批次                    │
│  ├── app/services/csv_import.py  解析 + 校验 + 去重 + 事务入库     │
│  ├── app/errors.py          统一错误响应                           │
│  └── SQLAlchemy 2.0 ORM + psycopg2 连接池                         │
└───────────────────────────────┬──────────────────────────────────┘
                                │ 5435
                                ▼
┌──────────────────── PostgreSQL 16 (Docker) ─────────────────────┐
│  container: feedback-intelligence-release-postgres               │
│  volume   : feedback-intelligence-release-pgdata                 │
│  network  : feedback-intelligence-release-net                    │
│  database : feedback_intelligence_release_dev                    │
└──────────────────────────────────────────────────────────────────┘
```

前端不直连公网、不访问 GitHub；唯一数据入口是 CSV 文件。

## 关键设计决策

| 决策 | 理由 |
| --- | --- |
| 预览 / 提交两阶段导入 | 产品经理需要在写库前看到字段识别、异常行、重复行；同时把解析成本前置。预览文件暂存 `.staging/<preview_id>.csv`，提交时用 SHA-256 校验内容未变，避免"预览 A 文件、提交 B 文件"。 |
| `issue_key` 作为唯一键 | 形如 `github_issue:123`，为未来多来源（Discourse、邮件）预留命名空间；数据库级 `UNIQUE(issue_key)` + `ON CONFLICT DO NOTHING` 双重保证幂等。 |
| 保留 `raw_payload` | 原始 CSV 行整行以 JSONB 存储，任何字段解析错误都可回溯；导入逻辑不修改用户原文（`body` 不做 markdown 清洗）。 |
| 标签用 JSONB + GIN | 反馈标签是多值且需要 `?|` / `?&` 查询；JSONB 比关联表更简单，JSONB GIN 索引支持包含查询与分面展开。 |
| 搜索用 `pg_trgm` GIN | `ILIKE '%关键词%'` 在 300–10000 条规模足够，trigram 索引避免全表扫描；不引入 Elasticsearch。 |
| 统计实时聚合 | 数据量小（Stage 1），实时 `COUNT/GROUP BY` 保证总览永远与数据库一致，不做缓存层，避免"统计与列表对不上"。 |
| 分面不受筛选影响 | 筛选下拉项展示全量分布，用户不会因为已选条件而丢失可选项；与 `applied_filters` 一起返回，便于前端回显。 |
| 服务端渲染 + 同源 rewrite | 列表/详情/总览在服务端取数，首屏即有真实数据；浏览器侧请求走 Next rewrite，后端无需为浏览器开 CORS（CORS 仍保留给本地调试）。 |
| 状态规范化 | CSV 中 `open/opened/开启/closed/已关闭` 等写法统一为 `open/closed/unknown`，保证统计口径稳定，原值留在 `raw_payload`。 |
| 时间容错 | 支持 ISO、`YYYY-MM-DD`、`YYYY/MM/DD HH:mm`、Unix 秒/毫秒时间戳、Excel 序列号；无法解析记为异常行而不是静默丢弃。 |
| 正文上限 200k 字符 | 超长正文截断入库并在预览告警，同时 `raw_payload` 保留完整原文；避免单行拖垮页面与索引。 |

## 导入事务时序

```
Client                FastAPI                    PostgreSQL            .staging
  │  POST /preview      │                           │                    │
  │────────────────────>│ 读取≤20MB、识别编码/分隔符  │                    │
  │                     │ 解析行 → 校验 → 标记重复    │◄── 查询已存在 key ──│
  │                     │ 写 <id>.csv + <id>.json ───┼───────────────────>│
  │<── preview_id ──────│                           │                    │
  │  POST /commit       │                           │                    │
  │────────────────────>│ 读 meta、校验 checksum ────┼───────────────────>│
  │                     │ BEGIN                     │                    │
  │                     │ INSERT import_batches ───>│                    │
  │                     │ INSERT feedback_items     │                    │
  │                     │   ON CONFLICT DO NOTHING  │                    │
  │                     │ UPDATE batch 统计          │                    │
  │                     │ COMMIT ──────────────────>│                    │
  │                     │ 删除暂存文件 ──────────────┼───────────────────>│
  │<── batch + 计数 ────│                           │                    │
```

失败路径：任何异常 → `ROLLBACK` → 另开 session 写一条 `status=failed` 的批次记录（保留失败原因）→ 返回统一错误；暂存文件在 TTL 后由下次预览/提交时清理。

## 后端模块职责

| 模块 | 职责 |
| --- | --- |
| `app/config.py` | `pydantic-settings` 读取 `.env`，集中管理连接串、上传限制、暂存目录 |
| `app/db.py` | Engine（`pool_pre_ping`）、`SessionLocal`、`Base`、`get_db` 依赖 |
| `app/models.py` | `FeedbackItem`、`ImportBatch` ORM 与索引定义 |
| `app/schemas.py` | 请求/响应 Pydantic 模型，OpenAPI 即文档 |
| `app/errors.py` | `ApiError` + 全局异常处理器，输出 `{error:{code,message,details}}` |
| `app/services/csv_import.py` | 编码/分隔符探测、表头映射、行解析、重复标记、暂存、事务提交、批次记录 |
| `app/api/*.py` | 薄路由层：参数校验 + 调用 service + 组装响应 |

## 前端模块职责

| 模块 | 职责 |
| --- | --- |
| `app/(dashboard)/layout.tsx` | 左侧导航 + 内容区骨架，统一间距与背景 |
| `app/(dashboard)/page.tsx` | 总览：统计卡片、来源分布、最近导入、最近反馈；`has_data=false` 时整页空状态 |
| `app/(dashboard)/feedback/page.tsx` | 服务端读取 `searchParams`，调用列表接口，渲染筛选器 + 表格 + 分页 |
| `app/(dashboard)/feedback/[id]/page.tsx` | 详情：原文、原始数据、元信息、标签、GitHub 外链；404 走 `notFound()` |
| `app/(dashboard)/import/page.tsx` | 导入向导 + 批次历史 |
| `components/import-wizard.tsx` | 客户端状态机：选择文件 → 预览 → 确认 → 结果；错误/告警折叠展示 |
| `components/feedback-filters.tsx` | URL 参数驱动筛选，可分享、可刷新保持 |
| `lib/api.ts` | 服务端/客户端统一请求封装，`ApiRequestError` 携带 code，`safeRequest` 转 `{ok}` 结果 |
| `lib/format.ts` | 日期、数字、文件大小、状态中文映射 |

## 隔离设计（与 LoopMate 及其他项目）

- 独立目录 项目根目录，未读取或修改 LoopMate 仓库。
- 独立 Compose project `feedback-intelligence-release`，容器、网络、数据卷均带项目前缀。
- PostgreSQL 绑定 `127.0.0.1:5435`，与 LoopMate 的 5432/55432/55433 无交集。
- 未执行任何 `docker system prune` / `volume prune`；未停止、重建他人容器。
- 端口选择：3102、8003 已被本机其他进程占用，改用 3202、8103 并记录在 README。

## AI 分析层（Stage 2）

```
浏览器 ── POST /api/feedback/{id}/analyze ──▶ FastAPI
                                          │ 1. 创建 analysis_run + analysis_run_items（queued）
                                          │ 2. BackgroundTasks 异步执行 process_run
                                          ▼
                                   LLMProvider（接口）
                                   ├── OpenAICompatibleProvider（真实模型）
                                   └── MockProvider（离线确定性模拟）
                                          │ 3. 解析 JSON → Pydantic 校验
                                          │ 4. 证据子串校验（quote in body）
                                          ▼
                          feedback_analyses（success / failed，逐条独立提交）
```

设计要点：

- **Provider 可替换**：`app/llm/base.py` 定义最小接口（`complete` / `test_connection`），`build_provider()` 依据配置选择实现；测试通过 `app.state.provider_factory` 注入脚本化 Provider，不需要改动业务代码。
- **任务持久化**：任务与每条反馈的执行状态都落库，页面通过 `GET /api/analysis/runs/{id}` 轮询进度，刷新后可从数据库恢复。
- **失败隔离**：每条反馈单独提交事务，单条失败只写一条 `analysis_status=failed` 记录；重试会新建任务，不覆盖旧结果。
- **证据校验**：后端逐条检查 `quote` 是否为 `feedback_items.body` 的准确子串（仅容忍首尾/连续空白差异），未通过的引用标记为无效且不计入有效证据。
- **密钥安全**：密钥只在后端进程中读取，接口仅返回掩码；错误信息经 `_scrub()` 去除明文密钥后落库/返回。

## 问题聚类层（Stage 3）

```
feedback_analyses.structured_result.problem_units
        │  load_units(): 每条反馈取最新成功分析，回退为单一合成单元
        ▼
┌─────────────────────────────────────────────┐
│ Layer 1  重复检测（正文标准化后完全一致）      │
│ Layer 2  TF-IDF + 字符 n-gram + 余弦 Top-K    │
│ Layer 3  严格连通合并 + 实体冲突防护            │
│ Layer 4  可选 AI 命名/摘要（需真实模型）        │
└─────────────────────────────────────────────┘
        │  issue_clusters + cluster_memberships
        ▼
人工审核：确认 / 拒绝 / 改名 / 合并 / 拆分 / 移动 / 移除
        │
        ▼  cluster_review_events（审计）
```

算法参数（`app/services/clustering.py`）：

| 参数 | 默认 | 说明 |
| --- | --- | --- |
| `ALGORITHM` | `tfidf_char_ngram` | 分词 + TF-IDF + 余弦 |
| `ALGORITHM_VERSION` | `stage3-v1` | 结果可追溯到算法版本 |
| `DEFAULT_THRESHOLD` | `0.30` | 相似度阈值，界面可调（0.30–0.95） |
| `HIGH_SIMILARITY` | `0.60` | 达到该分数记为 `same_problem`，否则 `related_problem` |
| `MAX_UNITS_FOR_PAIRWISE` | `4000` | 两两比较上限，超出截断并记录 |

设计要点：

- **问题单元级聚类**：成员键为 `(feedback_id, analysis_id, problem_unit_index)`，同一 Issue 的不同问题可进入不同聚类。
- **严格连通约束**：新成员必须与组内每个成员都达到阈值才能加入；A~B、B~C 不会自动推导 A~C，被拦截的配对计入 `skipped_transitive`。
- **实体冲突防护**：模型服务商（Ollama / OpenAI …）、文件格式（PDF / Markdown …）、操作系统不同时，只标记为「相关但不完全相同」，不直接合并。
- **不自动确认**：算法只产生 `proposed` 候选；`confirmed` 必须由人工操作，且同一问题单元不能同时被两个已确认聚类占用（数据库部分唯一索引兜底）。
- **审计与可追溯**：每次生成/确认/拒绝/合并/拆分/移动/移除都写 `cluster_review_events`，成员保留 `evidence` 与 `unit_snapshot`。
- **无 Embedding 也能运行**：本地 TF-IDF 即可完成基础聚类；Embedding / LLM 仅作为可选增强，未配置时不会伪造 AI 结果。

## 真实模型调用与截断保护（Stage 3.6）

```
分析任务 → resolve_effective_config（DB 配置优先）
        → OpenAICompatibleProvider.complete()
              ├─ response_format: json_object
              ├─ usage / finish_reason 解析
              ├─ finish_reason == "length" → LLMOutputTruncated（失败，不落库为成功）
              └─ 其余 → JSON 解析 + Pydantic 校验 + 证据逐字校验
        → feedback_analyses 保存 tokens / finish_reason
```

- `llm_max_tokens` 默认 8000；DeepSeek 在 3000 时会被截断（`finish_reason=length`），截断结果一律按失败处理。
- Token 用量与结束原因随分析结果持久化，用于真实实验的成本与稳定性统计。

## 模型配置层（Stage 3.5）

```
Settings 页面 ──PUT /api/ai/config──▶ ai_config.save_config
                                          │  加密（DPAPI / Fernet 回退）
                                          ▼
                                  ai_provider_configs（encrypted_api_key）
分析任务 ── resolve_effective_config ──▶ DB 配置 > 环境变量 > 未配置/Mock
                     │
                     ▼
             build_provider() ──▶ OpenAICompatibleProvider / MockProvider
```

- **配置解析**：`app/services/ai_config.py` 的 `resolve_effective_config()` 每次分析开始时重新读取数据库，因此网页保存后无需重启进程；`app.state.provider_factory` 仅用于测试注入。
- **密钥保护**：`app/services/secret_store.py` 优先调用 Windows DPAPI（`CryptProtectData`，绑定当前 Windows 用户），密文带 `dpapi:` 前缀；非 Windows 或缺少 `cryptography` 时报错而不是降级为明文。回退密钥文件位于 `backend/.secrets/`，已加入 `.gitignore`。
- **不泄露**：`GET /api/ai/config` 只返回 `api_key_masked`（首 4 + `***` + 末 4）；日志与异常经 `_scrub()` 处理；连接测试失败只返回稳定错误码与脱敏消息。
- **状态一致性**：配置指纹（provider/base_url/model/timeout/retries）与 `last_test_fingerprint` 比对，修改后 `last_test_stale=true`，避免显示过期测试结果。
- **失败语义**：数据库配置存在但解密失败时返回明确错误，不回退到 Mock，避免「界面显示 DeepSeek、实际用 Mock」。

## 可扩展性

- `source_type` + `source_name` 已支持多来源，新增来源只需新 `issue_key` 前缀与导入映射。
- `raw_payload` 保留原始行，AI 分类结果可独立成表并以 `feedback_item_id` 关联，无需改动主表。
- `import_batches.errors` 记录逐行失败原因，便于后续重试机制。
- 聚类结果独立于分析结果，后续 Stage 4 可在 `issue_clusters` 之上做频次、趋势与产品洞察，无需回写原始数据。

## 分类 / 子类型 / 证据质量（Stage 3.7）

```
LLM JSON ──► AnalysisResult（Pydantic 校验 + 归一化）
                │  feedback_type     产品问题类型（Bug/功能需求/…）
                │  feedback_nature   任务性质（产品反馈/仓库维护/文档/内部审计/…）
                │  feedback_subtype  受控词典 canonical key
                ▼
        analysis_taxonomy.normalize_*（未知值落回 other/unknown，不允许自造 slug）
                ▼
        evidence_quality.assess_quotes（逐字匹配 + informative + 词面相关性启发式）
                ▼
        feedback_analyses.structured_result / evidence_validation.quality
                ▼
        API 返回 *_label；旧记录在读取时派生 quality，不修改历史行
```

- 分类体系保持精简：只新增「任务性质」这一个正交维度，没有为单个样本增加大量类别。
- 子类型在 Schema、Prompt、后端归一化与前端展示四处统一；数据库只存 canonical key。
- 证据质量明确标注为启发式（`relevance_method` 语义、`note` 文案），低质量引用保留但不计入有效支撑，歧义一律要求人工复核。

## Stage 3.9 人工评测工作台

```
浏览器 /evaluations
   │  总览 / 列表 / 详情（原始反馈 + AI 结果 + 新旧对比）
   ▼
FastAPI app/api/evaluations.py
   │
   ├── services/evaluations.py
   │     ├── ensure_cases / list_cases / case_detail
   │     ├── save_evaluation（校验枚举、revision 乐观锁、事件记录）
   │     ├── refresh_case_status（无结论→pending；结论落后→needs_recheck）
   │     └── stats（仅已保存结论进分子，样本 < 5 标数据不足）
   │
   └── PostgreSQL：evaluation_cases / human_evaluations / evaluation_events
```

设计约束：

- 人工结论只引用 `analysis_id`，永不修改 `feedback_items` / `feedback_analyses`；AI 输出、规则判断、人工结论三层分离。
- 同一 Issue 每个分析版本最多一条当前结论（唯一约束），修改产生新 revision 并把前后快照写入事件表。
- 详情页按「原始反馈 → AI 结果 → 版本对比 → 人工评测 → 审核历史」分区；只有存在两个版本时才渲染对比。
- 统计接口不读取评测表单草稿，只有 `PUT` 成功保存后才计入通过率；样本不足时返回 `sufficient=false`，前端显示「数据不足」。

## Stage 3.10 自动评测层

```
/evaluations 页面
   ├─ AutoEvalOverview（客户端）── 手动触发 / 进度轮询 / 重试
   │        └─ POST /api/auto-evaluations/runs → BackgroundTasks
   └─ AutoEvaluationCard（服务端）── GET /api/auto-evaluations/analyses/{id}

自动评测服务
   ├─ select_targets：全部成功分析（按 analysis 而非 issue）
   ├─ 规则层 auto_rules：逐字匹配 / 低信息引用 / 子类型词典 / 单元结构 / 性质冲突
   ├─ LLM-as-a-Judge：独立 Prompt，八维 JSON，禁止补造与把推测当事实
   ├─ apply_rule_caps：规则只能下调判定
   └─ 持久化：auto_evaluation_runs + auto_evaluation_results（与人工评测完全分表）
```

- 模型来源复用网页配置（`build_provider_from_session`），没有配置时明确 409，不静默回退 Mock；本地 / E2E 仅在显式 `AUTO_EVAL_MOCK_JUDGE=true` 时使用 MockJudgeProvider。
- 批次按条提交事务；失败项独立记录，重试生成新批次，不覆盖历史。
- 统计只取每条分析的「最新一次成功自动评测」；失败批次保留在历史中但不重复计入失败指标。
- 自动评测是评审模型判断（LLM-as-a-Judge）与规则检查，不是 Ground Truth，也不是模型准确率。


## Stage 3.11 校准层

```
auto_evaluation_results (Stage 3.10, 只读)
        │
        ├── analysis_versions.py     版本能力（stage2-v1 / stage3.7-v1）
        ├── analysis_taxonomy.py     LEGACY_SUBTYPE_MAP → canonical / ambiguous
        ├── services/auto_rules.py   确定性证据与结构检查
        └── services/auto_calibration.py
                ├── 八维重算（not_evaluable / uncertain / incorrect 区分）
                ├── evidence_metrics（exact_match / support / coverage）
                ├── 确定性 overall 聚合 + 复核触发
                └── auto_evaluation_calibrations（method_version = stage3.11-v1）
```

校准是纯离线重放：不构造新的 Judge 输出、不调用模型；`POST /calibrations` 按 `method_version` 幂等，同版本即使 `force` 也复用已有结果，规则变化必须升级 `method_version` 才会生成独立批次。批次通过 `superseded_by_batch_id` 形成可追溯的替代链，历史执行计数不被改写；统计只使用当前有效批次的结果。原始结果与校准结果通过 `result_id` 关联，前端并排展示，统计分开计算。

## Stage 4 产品洞察与可解释优先级

```
feedback_items + feedback_analyses (最新 stage3.7-v1)
        │
        ├─ P4.1 insights.py（本地确定性）
        │      ├─ 问题归并：标签/关键词 Jaccard + 标题相似，阈值合并，人工可追溯
        │      ├─ 主题：关键词规则 + 标签映射，多标签、按 Issue 去重
        │      ├─ 证据：只接受逐字匹配的引用，忽略无效引用
        │      └─ 快照：insight_runs/problems/clusters/members/themes
        │
        └─ P4.2 priority.py（本地确定性，0 次模型调用）
               ├─ impact_observations：类型/模块/严重度/范围/规避/复现
               ├─ 评分：30/25/20/15/10 线性加权，缺失维度显式记录
               ├─ priority_assessments：P0/P1/P2/P3 + 可解释依据
               └─ 基线：300 条全量状态/月份/标签（不与 49 条样本混算）
```

原则：快照可重建、统计以唯一 Issue 为口径、算法分数不冒充准确率、缺失数据不伪造数值、页面只读且不自动调用模型。

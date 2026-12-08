import { CheckCircle2, CircleSlash } from "lucide-react";

import { AISettingsCard } from "@/components/ai-settings-card";
import { Card, CardHeader, PageHeader } from "@/components/ui";
import { api, safeRequest } from "@/lib/api";
import { formatDateTime } from "@/lib/format";
import type { LLMConfig } from "@/lib/types";

export const dynamic = "force-dynamic";

export default async function SettingsPage() {
  const [health, stats, aiConfig] = await Promise.all([
    safeRequest(api.health),
    safeRequest(api.stats),
    safeRequest(api.aiConfig),
  ]);

  const config: LLMConfig | null = aiConfig.ok ? aiConfig.data : null;

  const rows = [
    { label: "平台名称", value: "Feedback Intelligence" },
    { label: "当前阶段", value: "Stage 2 · AI 反馈分析引擎" },
    { label: "前端框架", value: "Next.js 15 · React 19 · Tailwind CSS" },
    { label: "后端框架", value: "FastAPI · SQLAlchemy 2 · Alembic" },
    { label: "数据库", value: "PostgreSQL 16（独立实例，端口 5434）" },
    { label: "数据来源", value: "Cherry Studio GitHub Issues" },
  ];

  const apiOnline = health.ok && health.data.database === "up";

  return (
    <>
      <PageHeader
        title="设置"
        description="平台基础信息与运行环境说明，本阶段不包含可编辑配置。"
      />

      <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
        <Card>
          <CardHeader title="基础信息" description="Stage 2 固定配置" />
          <dl className="divide-y divide-slate-100 px-5">
            {rows.map((row) => (
              <div key={row.label} className="flex items-center justify-between gap-6 py-3">
                <dt className="text-[12.5px] text-slate-500">{row.label}</dt>
                <dd className="text-right text-[12.5px] font-medium text-slate-800">
                  {row.value}
                </dd>
              </div>
            ))}
          </dl>
        </Card>

        <div className="space-y-5">
          <Card>
            <CardHeader title="服务状态" description="实时检查后端 API 与数据库连通性" />
            <div className="space-y-3 px-5 py-4">
              {apiOnline ? (
                <>
                  <div className="flex items-center gap-2 text-[12.5px] text-slate-700">
                    <CheckCircle2 size={16} className="text-emerald-500" />
                    后端 API 正常，数据库连接可用
                    <span className="text-[11px] text-slate-400">
                      v{health.data.version}
                    </span>
                  </div>
                  <div className="rounded-lg bg-slate-50 px-3 py-2.5 text-[11.5px] text-slate-500">
                    {stats.ok ? (
                      <>
                        当前数据库中共有{" "}
                        <span className="font-medium text-slate-700">
                          {stats.data.total_feedback}
                        </span>{" "}
                        条反馈记录
                        {stats.data.last_import_at
                          ? `，最近一次导入于 ${formatDateTime(stats.data.last_import_at)}`
                          : "，尚未导入任何数据"}
                        。
                      </>
                    ) : (
                      <>统计数据暂时不可用：{stats.error}</>
                    )}
                  </div>
                </>
              ) : (
                <div className="flex items-center gap-2 text-[12.5px] text-red-600">
                  <CircleSlash size={16} />
                  {health.ok ? "数据库连接异常" : health.error}
                </div>
              )}
            </div>
          </Card>

          <Card>
            <CardHeader title="数据源说明" />
            <div className="px-5 py-4 text-[12.5px] leading-6 text-slate-600">
              <p>
                本阶段仅以 Cherry Studio 的 GitHub Issues 为数据来源，通过 CSV
                导入方式接入。导入时会完整保留原始正文与原始行数据，不做改写。
              </p>
              <p className="mt-2 text-[11.5px] text-slate-400">
                GitHub 仓库：CherryHQ/cherry-studio · Issue 唯一键格式：
                github_issue:&#123;编号&#125;
              </p>
            </div>
          </Card>
        </div>
      </div>

      <div className="mt-5">
        <AISettingsCard config={config} />
      </div>
    </>
  );
}

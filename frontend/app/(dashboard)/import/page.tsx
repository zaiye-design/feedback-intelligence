import { ImportWizard } from "@/components/import-wizard";
import { BackendError, Card, CardHeader, EmptyState, PageHeader } from "@/components/ui";
import { api, safeRequest } from "@/lib/api";
import {
  batchStatusClass,
  batchStatusLabel,
  formatDateTime,
  formatFileSize,
} from "@/lib/format";
import { UploadCloud } from "lucide-react";

export const dynamic = "force-dynamic";

export default async function ImportPage() {
  const result = await safeRequest(() => api.batches(1, 20));

  return (
    <>
      <PageHeader
        title="数据导入"
        description="上传 CSV 文件，校验字段与重复数据，确认后写入数据库。"
      />

      <ImportWizard />

      <div className="mt-6">
        {!result.ok ? (
          <BackendError message={result.error} />
        ) : (
          <Card>
            <CardHeader
              title="导入批次记录"
              description="每次正式导入都会生成一条批次记录，用于追溯数据来源。"
            />
            {result.data.items.length === 0 ? (
              <EmptyState
                icon={UploadCloud}
                title="暂无导入记录"
                description="完成第一次 CSV 导入后，批次记录会显示在这里。"
              />
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full min-w-[860px] text-left text-[12.5px]">
                  <thead>
                    <tr className="border-b border-slate-100 text-[11.5px] uppercase tracking-wide text-slate-400">
                      <th className="px-5 py-2.5 font-medium">批次</th>
                      <th className="px-3 py-2.5 font-medium">文件名</th>
                      <th className="px-3 py-2.5 font-medium">来源</th>
                      <th className="px-3 py-2.5 text-right font-medium">总行数</th>
                      <th className="px-3 py-2.5 text-right font-medium">成功</th>
                      <th className="px-3 py-2.5 text-right font-medium">跳过</th>
                      <th className="px-3 py-2.5 text-right font-medium">失败</th>
                      <th className="px-3 py-2.5 font-medium">状态</th>
                      <th className="px-5 py-2.5 font-medium">导入时间</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {result.data.items.map((batch) => (
                      <tr key={batch.id} className="hover:bg-slate-50/70">
                        <td className="px-5 py-3 tabular-nums text-slate-400">#{batch.id}</td>
                        <td className="max-w-[240px] truncate px-3 py-3 text-slate-700">
                          {batch.filename}
                          <span className="ml-1.5 text-[11px] text-slate-400">
                            {formatFileSize(batch.file_size)}
                          </span>
                        </td>
                        <td className="px-3 py-3 text-slate-600">{batch.source_name}</td>
                        <td className="px-3 py-3 text-right tabular-nums text-slate-600">
                          {batch.total_rows}
                        </td>
                        <td className="px-3 py-3 text-right tabular-nums text-emerald-600">
                          {batch.imported_count}
                        </td>
                        <td className="px-3 py-3 text-right tabular-nums text-amber-600">
                          {batch.skipped_count}
                        </td>
                        <td className="px-3 py-3 text-right tabular-nums text-red-600">
                          {batch.failed_count}
                        </td>
                        <td className="px-3 py-3">
                          <span
                            className={`inline-flex rounded-full px-2 py-0.5 text-[11px] font-medium ring-1 ring-inset ${batchStatusClass(batch.status)}`}
                          >
                            {batchStatusLabel(batch.status)}
                          </span>
                        </td>
                        <td className="px-5 py-3 text-[11.5px] text-slate-500">
                          {formatDateTime(batch.completed_at ?? batch.created_at)}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Card>
        )}
      </div>
    </>
  );
}

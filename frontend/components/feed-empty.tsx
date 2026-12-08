import Link from "next/link";
import { Inbox } from "lucide-react";

import { EmptyState } from "@/components/ui";

export function FeedEmpty({ filtered }: { filtered: boolean }) {
  if (filtered) {
    return (
      <EmptyState
        icon={Inbox}
        title="没有匹配的反馈"
        description="当前筛选条件下没有结果。可以尝试减少关键词、切换状态或清空筛选条件。"
        actionHref="/feedback"
        actionLabel="清空筛选"
      />
    );
  }
  return (
    <EmptyState
      icon={Inbox}
      title="暂无反馈数据"
      description="平台还没有导入任何反馈。导入 Cherry Studio 的原始 CSV 后，反馈会出现在这里。"
      actionHref="/import"
      actionLabel="前往数据导入"
    />
  );
}

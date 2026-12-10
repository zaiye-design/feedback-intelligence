"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  ClipboardCheck,
  LayoutDashboard,
  Layers,
  MessageSquareText,
  Settings,
  Sparkles,
  UploadCloud,
} from "lucide-react";

const NAV_ITEMS = [
  { href: "/", label: "数据总览", icon: LayoutDashboard, exact: true },
  { href: "/feedback", label: "用户反馈", icon: MessageSquareText, exact: false },
  { href: "/clusters", label: "问题聚类", icon: Layers, exact: false },
  { href: "/evaluations", label: "人工评测", icon: ClipboardCheck, exact: false },
  { href: "/insights", label: "产品洞察", icon: Sparkles, exact: false },
  { href: "/import", label: "数据导入", icon: UploadCloud, exact: false },
  { href: "/settings", label: "设置", icon: Settings, exact: false },
];

export function Sidebar() {
  const pathname = usePathname();

  return (
    <aside className="fixed inset-y-0 left-0 z-20 flex w-[232px] flex-col border-r border-slate-200 bg-white">
      <div className="flex h-16 items-center gap-2.5 border-b border-slate-100 px-5">
        <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-slate-900 text-[13px] font-semibold text-white">
          FI
        </div>
        <div className="leading-tight">
          <div className="text-[13.5px] font-semibold text-slate-900">
            Feedback Intelligence
          </div>
          <div className="text-[11px] text-slate-500">用户反馈分析平台</div>
        </div>
      </div>

      <nav className="flex-1 space-y-1 px-3 py-4" aria-label="主导航">
        {NAV_ITEMS.map((item) => {
          const active = item.exact
            ? pathname === item.href
            : pathname === item.href || pathname.startsWith(`${item.href}/`);
          const Icon = item.icon;
          return (
            <Link
              key={item.href}
              href={item.href}
              aria-current={active ? "page" : undefined}
              className={[
                "flex items-center gap-2.5 rounded-lg px-3 py-2 text-[13.5px] transition-colors",
                active
                  ? "bg-slate-100 font-medium text-slate-900"
                  : "text-slate-600 hover:bg-slate-50 hover:text-slate-900",
              ].join(" ")}
            >
              <Icon
                size={17}
                strokeWidth={1.9}
                className={active ? "text-slate-900" : "text-slate-500"}
              />
              {item.label}
            </Link>
          );
        })}
      </nav>

      <div className="border-t border-slate-100 px-5 py-4">
        <div className="inline-flex items-center gap-1.5 rounded-full bg-slate-100 px-2 py-1 text-[11px] font-medium text-slate-600">
          <span className="h-1.5 w-1.5 rounded-full bg-emerald-500" />
          Stage 4 · P4.2 优先级
        </div>
        <p className="mt-2 text-[11px] leading-5 text-slate-400">
          {process.env.NEXT_PUBLIC_SYNTHETIC_DEMO === "true"
            ? "演示环境 · 合成样本 / Mock"
            : "数据来源见导入批次"}
        </p>
      </div>
    </aside>
  );
}

import Link from "next/link";

export default function NotFound() {
  return (
    <div className="flex min-h-screen flex-col items-center justify-center bg-slate-50 px-6 text-center">
      <div className="text-[12px] font-medium uppercase tracking-widest text-slate-400">
        404
      </div>
      <h1 className="mt-2 text-[20px] font-semibold text-slate-900">页面或反馈不存在</h1>
      <p className="mt-1 text-[13px] text-slate-500">
        该反馈可能已被删除，或链接地址有误。
      </p>
      <Link
        href="/feedback"
        className="mt-5 inline-flex rounded-lg bg-slate-900 px-3.5 py-2 text-[12.5px] font-medium text-white hover:bg-slate-800"
      >
        返回反馈列表
      </Link>
    </div>
  );
}

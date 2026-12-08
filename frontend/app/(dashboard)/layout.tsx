import { Sidebar } from "@/components/sidebar";

export default function DashboardLayout({ children }: { children: React.ReactNode }) {
  return (
    <div className="min-h-screen bg-slate-50">
      <Sidebar />
      <div className="pl-[232px]">
        <main className="mx-auto w-full max-w-[1280px] px-8 py-8">{children}</main>
      </div>
    </div>
  );
}

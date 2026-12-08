import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: {
    default: "Feedback Intelligence",
    template: "%s · Feedback Intelligence",
  },
  description: "面向 AI 产品经理的用户反馈分析平台 · Stage 1",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="zh-CN">
      <body>{children}</body>
    </html>
  );
}

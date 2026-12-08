/**
 * 生成 Stage 2 验收截图。
 *
 * 前置条件：
 *   - 后端以 LLM_PROVIDER=mock 启动（http://127.0.0.1:8103）
 *   - 前端 http://127.0.0.1:3202 已启动
 *   - 已导入 Stage 2 测试数据（脚本会自行触发一次批量分析）
 *
 * 截图只包含带【S2】/s2_user 标记的测试数据，不涉及真实用户数据与密钥。
 */
import { mkdir } from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";

import { chromium } from "@playwright/test";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const BASE = process.env.SCREENSHOT_BASE_URL ?? "http://127.0.0.1:3202";
const OUT = path.resolve(__dirname, "..", "..", "artifacts", "stage-2");

async function main() {
  await mkdir(OUT, { recursive: true });
  const browser = await chromium.launch({ channel: "chrome", headless: true });
  const page = await browser.newPage({
    viewport: { width: 1440, height: 900 },
    deviceScaleFactor: 1,
    locale: "zh-CN",
  });

  const shot = (name, options = {}) =>
    page.screenshot({ path: path.join(OUT, name), ...options });

  await page.goto(`${BASE}/feedback?title=S2`, { waitUntil: "networkidle" });
  await page.getByLabel("选择 【S2】无法连接本地 Ollama 服务").check();
  await page.getByLabel("选择 【S2】希望支持会话导出为 Markdown").check();
  await shot("01-feedback-list-ai.png");

  await page.getByRole("button", { name: /批量 AI 分析（2）/ }).click();
  await page.getByText(/已完成/).first().waitFor({ timeout: 30_000 });
  await shot("02-batch-progress.png");

  await page.goto(`${BASE}/feedback?title=多问题反馈`, { waitUntil: "networkidle" });
  await page.getByRole("link", { name: "【S2】多问题反馈：界面卡顿且导出失败" }).click();
  await page.waitForURL(/\/feedback\/\d+/, { timeout: 15_000 });
  await page.getByRole("heading", { name: "AI 分析" }).waitFor();
  await shot("03-feedback-detail-ai.png");

  await page.getByRole("link", { name: /查看完整分析与审核/ }).click();
  await page.waitForURL(/\/analyses\/\d+/, { timeout: 15_000 });
  await page.getByRole("heading", { name: "核心问题" }).waitFor();
  await shot("04-analysis-detail.png", { fullPage: true });

  await page.getByText("人工审核").first().scrollIntoViewIfNeeded();
  await shot("05-analysis-review.png");

  await page.goto(`${BASE}/feedback?title=多问题反馈`, { waitUntil: "networkidle" });
  await page.getByRole("link", { name: "【S2】多问题反馈：界面卡顿且导出失败" }).click();
  await page.waitForURL(/\/feedback\/\d+/, { timeout: 15_000 });
  await page.getByText("历史分析记录").click();
  await shot("06-analysis-history.png");

  await page.goto(`${BASE}/settings`, { waitUntil: "networkidle" });
  await page.getByRole("button", { name: "测试连接" }).click();
  await page.getByText(/Mock 模式无需连接真实模型服务/).waitFor();
  await shot("07-settings-model.png", { fullPage: true });

  await browser.close();
  console.log("stage 2 screenshots saved to", OUT);
}

main().catch((error) => {
  console.error(error);
  process.exit(1);
});

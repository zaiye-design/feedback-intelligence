/**
 * 生成 Stage 1 验收截图。
 *
 * 运行前置条件：
 *   - 后端 http://127.0.0.1:8103 与前端 http://127.0.0.1:3202 已启动
 *   - 数据库为空（先运行 backend/scripts/clean_test_data.py 或手动清空）
 *
 * 用法：node scripts/screenshots.mjs
 * 输出：../artifacts/stage-1/
 */
import { mkdir } from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { chromium } from "@playwright/test";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const OUT_DIR = path.resolve(__dirname, "..", "..", "artifacts", "stage-1");
const CSV = path.resolve(__dirname, "..", "e2e", "fixtures", "e2e-feedback.csv");
const BASE = "http://127.0.0.1:3202";

const shot = async (page, name, fullPage = false) => {
  await page.waitForTimeout(350);
  await page.screenshot({ path: path.join(OUT_DIR, name), fullPage });
  console.log("saved", name);
};

const main = async () => {
  await mkdir(OUT_DIR, { recursive: true });
  const browser = await chromium.launch({ channel: "chrome", headless: true });
  const context = await browser.newContext({
    viewport: { width: 1440, height: 900 },
    locale: "zh-CN",
    timezoneId: "Asia/Shanghai",
    deviceScaleFactor: 1,
  });
  const page = await context.newPage();

  await page.goto(BASE);
  await page.getByRole("heading", { name: "数据总览" }).waitFor();
  await shot(page, "01-overview-empty.png");

  await page.goto(`${BASE}/feedback`);
  await page.getByRole("heading", { name: "用户反馈" }).waitFor();
  await shot(page, "02-feedback-empty.png");

  await page.goto(`${BASE}/import`);
  await page.getByRole("heading", { name: "数据导入" }).waitFor();
  await shot(page, "03-import-idle.png");

  await page.setInputFiles('input[type="file"]', CSV);
  await page.getByText("字段识别结果").waitFor();
  await shot(page, "04-import-preview.png", true);

  await page.getByRole("button", { name: /确认导入 \d+ 条/ }).click();
  await page.getByRole("heading", { name: "导入完成" }).waitFor();
  await shot(page, "05-import-result.png", true);

  await page.goto(BASE);
  await page.getByText("最近反馈").waitFor();
  await shot(page, "06-overview-data.png", true);

  await page.goto(`${BASE}/feedback`);
  await page.getByText("无法连接本地 Ollama 服务").waitFor();
  await shot(page, "07-feedback-list.png", true);

  await page.getByRole("link", { name: "无法连接本地 Ollama 服务" }).click();
  await page.getByText("原始正文").waitFor();
  await shot(page, "08-feedback-detail.png", true);

  await page.goto(`${BASE}/settings`);
  await page.getByRole("heading", { name: "设置" }).waitFor();
  await shot(page, "09-settings.png", true);

  await browser.close();
};

main().catch((error) => {
  console.error(error);
  process.exit(1);
});

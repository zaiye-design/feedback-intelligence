import { chromium } from "playwright";
import path from "node:path";
import fs from "node:fs";

const BASE = "http://127.0.0.1:3202";
const OUT = path.resolve("..", "artifacts", "stage-4", "p4.0b");
fs.mkdirSync(OUT, { recursive: true });

const browser = await chromium.launch({ channel: "chrome", headless: true });
const context = await browser.newContext({
  viewport: { width: 1440, height: 900 },
  locale: "zh-CN",
  timezoneId: "Asia/Shanghai",
});
const page = await context.newPage();

async function shot(name, fullPage = false) {
  if (fullPage) {
    await page.addStyleTag({
      content: "aside{position:absolute!important;top:0!important;height:auto!important;}",
    });
  }
  await page.screenshot({ path: path.join(OUT, name), fullPage });
  console.log("saved", name);
}

await page.goto(`${BASE}/feedback?analysis_status=analyzed&page_size=20`, { waitUntil: "networkidle" });
await page.locator("table tbody tr").first().waitFor();
await page.waitForTimeout(600);
await shot("01-feedback-analyzed.png");

await page.goto(`${BASE}/analyses/311`, { waitUntil: "networkidle" });
await page.getByRole("heading", { name: "核心问题" }).waitFor();
await shot("02-analysis-25724-detail.png", true);

await page.goto(`${BASE}/evaluations`, { waitUntil: "networkidle" });
await page.getByText("已完成评测").first().waitFor();
await shot("03-auto-eval-overview.png", true);

await page.goto(`${BASE}/evaluations/11`, { waitUntil: "networkidle" });
await page.getByText("自动评测").first().waitFor();
await shot("04-auto-eval-detail-25919.png", true);

await page.goto(`${BASE}/evaluations`, { waitUntil: "networkidle" });
await page.locator("text=校准批次历史").scrollIntoViewIfNeeded();
await shot("05-calibration-batches.png");

await browser.close();

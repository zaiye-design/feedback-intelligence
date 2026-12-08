import { chromium } from "playwright";
import fs from "node:fs";
import path from "node:path";

const BASE = process.env.BASE_URL ?? "http://127.0.0.1:3202";
const OUT = path.resolve("..", "artifacts", "stage-4", "p4.2");
fs.mkdirSync(OUT, { recursive: true });

const browser = await chromium.launch({ channel: "chrome", headless: true });
const page = await browser.newPage({ viewport: { width: 1440, height: 900 }, locale: "zh-CN" });

async function shot(name, fullPage = false) {
  if (fullPage) {
    await page.addStyleTag({
      content: "aside{position:absolute!important;top:0!important;height:auto!important;}",
    });
  }
  await page.screenshot({ path: path.join(OUT, name), fullPage });
  console.log("saved", name);
}

await page.goto(`${BASE}/insights`, { waitUntil: "networkidle" });
await page.getByRole("heading", { name: "产品洞察", level: 1 }).waitFor();
await shot("01-insights-overview.png", true);

await page.goto(`${BASE}/insights/trends`, { waitUntil: "networkidle" });
await page.getByRole("heading", { name: "历史基线与时间分布", level: 1 }).waitFor();
await shot("02-trends.png", true);

await page.goto(`${BASE}/insights/priorities`, { waitUntil: "networkidle" });
await page.getByRole("heading", { name: "优先级矩阵", level: 1 }).waitFor();
await shot("03-priorities.png", true);

await page.goto(`${BASE}/insights/priorities/23317`, { waitUntil: "networkidle" });
await page.getByRole("heading", { name: "#23317" }).waitFor();
await shot("04-priority-detail.png", true);

await page.goto(`${BASE}/insights/report`, { waitUntil: "networkidle" });
await page.getByRole("heading", { name: "产品洞察报告", level: 1 }).waitFor();
await shot("05-report.png", true);

await browser.close();
console.log("P4.2 screenshots saved to", OUT);

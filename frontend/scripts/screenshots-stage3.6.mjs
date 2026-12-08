// Stage 3.6 screenshots: real DeepSeek analysis results and real clustering run.
// Requires backend (8103) + frontend (3202) running with the 12 real analyses.
import { chromium } from "playwright";
import path from "node:path";
import { fileURLToPath } from "node:url";

const BASE = process.env.APP_BASE_URL || "http://127.0.0.1:3202";
const OUT = fileURLToPath(new URL("../../artifacts/stage-3.6", import.meta.url));

const browser = await chromium.launch({ channel: "chrome", headless: true });
const context = await browser.newContext({
  viewport: { width: 1440, height: 900 },
  locale: "zh-CN",
  deviceScaleFactor: 1,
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

async function goto(url) {
  await page.goto(`${BASE}${url}`, { waitUntil: "networkidle" });
}

// 01: real DeepSeek analysis detail for issue #25919 (analysis #282).
await goto("/analyses/282");
await page.getByRole("heading", { name: "核心问题" }).waitFor();
await shot("01-analysis-25919-real.png", true);

// 02: feedback list filtered to analyzed items (12 real issues -> 5 per page).
await goto("/feedback?analysis_status=analyzed");
await page.getByRole("heading", { name: "用户反馈" }).waitFor();
await shot("02-feedback-analyzed.png");

// 03: clustering overview after the real 12-issue run (no candidates at 0.30).
await goto("/clusters");
await page.getByRole("heading", { name: "问题聚类" }).waitFor();
await shot("03-cluster-overview-real.png", true);

await browser.close();

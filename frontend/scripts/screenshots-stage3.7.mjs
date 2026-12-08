// Stage 3.7 screenshots: taxonomy labels + evidence quality on stored analyses.
// "before" reference is artifacts/stage-3.6/01-analysis-25919-real.png (captured
// before this stage's UI changes). Backend 8103 + frontend 3202 must be running.
import { chromium } from "playwright";
import path from "node:path";
import { fileURLToPath } from "node:url";

const BASE = process.env.APP_BASE_URL || "http://127.0.0.1:3202";
const OUT = fileURLToPath(new URL("../../artifacts/stage-3.7", import.meta.url));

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

// #25919: subtype now rendered with a Chinese label, evidence quality summary.
await goto("/analyses/282");
await page.getByRole("heading", { name: "核心问题" }).waitFor();
await shot("01-after-analysis-25919.png", true);

// #19899: low-information quotes are flagged instead of silently counted valid.
await goto("/analyses/287");
await page.getByRole("heading", { name: "核心问题" }).waitFor();
await shot("02-after-analysis-19899-evidence.png", true);

// #19830: task nature shown separately from product type (legacy row keeps null
// nature, so this screenshot documents the current persisted state honestly).
await goto("/analyses/294");
await page.getByRole("heading", { name: "核心问题" }).waitFor();
await shot("03-analysis-19830-nature-state.png", true);

await browser.close();
console.log("stage 3.7 screenshots saved to", OUT);

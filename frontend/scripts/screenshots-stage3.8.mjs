// Stage 3.8 screenshots: real DeepSeek re-analysis of the 4 verification issues.
// Backend 8103 + frontend 3202 must be running; analyses 304-307 are the new rows.
import { chromium } from "playwright";
import path from "node:path";
import fs from "node:fs";
import { fileURLToPath } from "node:url";

const BASE = process.env.APP_BASE_URL || "http://127.0.0.1:3202";
const OUT = fileURLToPath(new URL("../../artifacts/stage-3.8", import.meta.url));
fs.mkdirSync(OUT, { recursive: true });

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

async function open(id) {
  await page.goto(`${BASE}/analyses/${id}`, { waitUntil: "networkidle" });
  await page.getByRole("heading", { name: "核心问题" }).waitFor();
}

// A. #19830 — feedback_nature internal_audit 与产品类型分离
await open(304);
await shot("01-19830-nature-internal-audit.png", true);

// B. #19862 — canonical subtype agent_workspace_root + 中文标签
await open(305);
await shot("02-19862-subtype-canonical.png", true);

// C. #19899 — 证据质量 weak，引用低信息内容被标记并触发人工复核
await open(306);
await shot("03-19899-evidence-quality.png", true);

// D. #25919 — 正常功能需求对照
await open(307);
await shot("04-25919-regression.png", true);

await browser.close();
console.log("stage 3.8 screenshots saved to", OUT);

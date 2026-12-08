import { chromium } from "@playwright/test";
import path from "node:path";
import { fileURLToPath } from "node:url";

const BASE = "http://127.0.0.1:3202";
const OUT = fileURLToPath(new URL("../../artifacts/stage-3.11", import.meta.url));

const browser = await chromium.launch({ channel: "chrome", headless: true });
const page = await browser.newPage({ viewport: { width: 1440, height: 1000 }, locale: "zh-CN" });

async function shot(name, fullPage = false) {
  if (fullPage) {
    await page.addStyleTag({
      content: "aside{position:absolute!important;top:0!important;height:auto!important;}",
    });
  }
  await page.screenshot({ path: path.join(OUT, name), fullPage });
  console.log("saved", name);
}

await page.goto(`${BASE}/evaluations`, { waitUntil: "networkidle" });
await page.getByText("Stage 3.11 离线校准").waitFor();
await shot("01-calibration-overview.png", true);

// #25919 详情：原始 Judge + 校准结果
await page.goto(`${BASE}/evaluations?issue_number=25919`, { waitUntil: "networkidle" });
await page.getByRole("link", { name: /Default the Paintings image size/ }).first().click();
await page.waitForURL(/\/evaluations\/\d+/, { timeout: 15000 });
await page.getByText("Stage 3.11 离线校准").waitFor();
await shot("02-calibration-detail-25919.png", true);

// 旧版样本：nature not_evaluable
await page.goto(`${BASE}/evaluations?issue_number=19816`, { waitUntil: "networkidle" });
await page.getByRole("link", { name: /Notes tree rename editor/ }).first().click();
await page.waitForURL(/\/evaluations\/\d+/, { timeout: 15000 });
await page.getByText("旧版分析缺少该字段").first().waitFor();
await shot("03-not-evaluable-legacy.png", true);

await browser.close();

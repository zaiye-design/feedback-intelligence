import { chromium } from "playwright";
import { fileURLToPath } from "node:url";

const BASE = "http://127.0.0.1:3202";
const browser = await chromium.launch({ channel: "chrome", headless: true });
const context = await browser.newContext({ viewport: { width: 1440, height: 900 }, locale: "zh-CN" });
const page = await context.newPage();
const out = fileURLToPath(new URL("../../artifacts/stage-3", import.meta.url));
for (const [name, url] of [
  ["_p-overview", "/clusters"],
  ["_p-candidates", "/clusters/candidates"],
  ["_p-detail", "/clusters/6"],
]) {
  await page.goto(BASE + url, { waitUntil: "networkidle" });
  await page.waitForTimeout(500);
  await page.screenshot({ path: `${out}/${name}.png`, fullPage: true });
  console.log("saved", name);
}
await browser.close();

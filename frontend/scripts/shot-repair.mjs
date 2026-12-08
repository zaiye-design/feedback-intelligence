import { chromium } from "@playwright/test";
import { mkdirSync } from "node:fs";
import { fileURLToPath } from "node:url";

const BASE = "http://127.0.0.1:3202";
const OUT = fileURLToPath(new URL("../../artifacts/data-repair", import.meta.url));
mkdirSync(OUT, { recursive: true });

const browser = await chromium.launch({ channel: "chrome", headless: true });
const page = await browser.newPage({ viewport: { width: 1440, height: 1100 }, locale: "zh-CN", timezoneId: "Asia/Shanghai" });

await page.goto(`${BASE}/feedback`, { waitUntil: "networkidle" });
await page.getByRole("heading", { name: "用户反馈" }).waitFor();
await page.waitForTimeout(700);
await page.screenshot({ path: `${OUT}/01-feedback-list-repaired.png` });

await page.goto(`${BASE}/feedback/645`, { waitUntil: "networkidle" });
await page.waitForTimeout(700);
await page.screenshot({ path: `${OUT}/02-feedback-detail-25919.png`, fullPage: true });

await browser.close();
console.log("saved");

import path from "node:path";
import { mkdir } from "node:fs/promises";
import { chromium } from "playwright";

const BASE = process.env.SCREENSHOT_BASE ?? "http://127.0.0.1:3202";
const OUT = path.resolve(process.cwd(), "..", "artifacts", "stage-3.9");

async function main() {
  await mkdir(OUT, { recursive: true });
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

  await page.goto(`${BASE}/evaluations`, { waitUntil: "networkidle" });
  await page.getByRole("heading", { name: "人工评测" }).waitFor();
  await shot("01-evaluation-overview.png", true);

  await page.getByText("评测列表").scrollIntoViewIfNeeded();
  await shot("02-evaluation-list.png");

  await page.goto(`${BASE}/evaluations?issue_number=25919`, { waitUntil: "networkidle" });
  await page.getByRole("link", { name: /查看详情|开始评测/ }).first().click();
  await page.waitForURL(/\/evaluations\/\d+/, { timeout: 15_000 });
  await page.getByRole("heading", { name: "原始反馈" }).waitFor();
  await shot("03-evaluation-detail-25919.png", true);

  await page.getByRole("heading", { name: /历史版本对比/ }).scrollIntoViewIfNeeded();
  await shot("04-version-comparison.png");

  await page.getByRole("heading", { name: "人工评测" }).scrollIntoViewIfNeeded();
  await shot("05-evaluation-form.png");

  await page.goto(`${BASE}/evaluations?status=pending_review`, { waitUntil: "networkidle" });
  await shot("06-pending-filter.png");

  await browser.close();
  console.log("stage 3.9 screenshots saved to", OUT);
}

main().catch((error) => {
  console.error(error);
  process.exit(1);
});

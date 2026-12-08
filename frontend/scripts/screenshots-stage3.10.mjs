import path from "node:path";
import { mkdir } from "node:fs/promises";
import { chromium } from "playwright";

const BASE = process.env.SCREENSHOT_BASE ?? "http://127.0.0.1:3202";
const OUT = path.resolve(process.cwd(), "..", "artifacts", "stage-3.10");

async function main() {
  await mkdir(OUT, { recursive: true });
  const browser = await chromium.launch({ channel: "chrome", headless: true });
  const page = await browser.newPage({ viewport: { width: 1440, height: 1100 }, locale: "zh-CN" });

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
  await page.getByText("LLM-as-a-Judge + 规则").waitFor();
  await shot("01-auto-evaluation-overview.png", true);

  await page.getByText("自动评测历史").scrollIntoViewIfNeeded();
  await shot("02-auto-evaluation-history.png");

  await page.goto(`${BASE}/evaluations?issue_number=25919`, { waitUntil: "networkidle" });
  await page.getByRole("link", { name: /查看详情|开始评测/ }).first().click();
  await page.waitForURL(/\/evaluations\/\d+/, { timeout: 15_000 });
  await page.getByRole("heading", { name: "自动评测" }).waitFor();
  await shot("03-auto-evaluation-detail-25919.png", true);

  await page.getByText("自动评测", { exact: true }).first().scrollIntoViewIfNeeded();
  await shot("04-auto-dimension-rule.png");

  await browser.close();
}

main().catch((error) => {
  console.error(error);
  process.exit(1);
});

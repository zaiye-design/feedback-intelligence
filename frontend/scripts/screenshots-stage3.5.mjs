import { chromium } from "playwright";
import { mkdir } from "node:fs/promises";
import path from "node:path";

const BASE = process.env.SCREENSHOT_BASE ?? "http://127.0.0.1:3202";
const OUT = path.resolve(process.env.SCREENSHOT_DIR ?? "../artifacts/stage-3.5");
// 仅用于截图演示的假密钥，不是真实凭证
const DEMO_KEY = "sk-demo-not-a-real-key-abcd";

async function main() {
  await mkdir(OUT, { recursive: true });
  const browser = await chromium.launch({ channel: "chrome" });
  const context = await browser.newContext({
    viewport: { width: 1440, height: 1000 },
    locale: "zh-CN",
    deviceScaleFactor: 1,
  });
  const page = await context.newPage();
  page.on("dialog", (dialog) => void dialog.accept());

  async function shot(name, fullPage = false) {
    if (fullPage) {
      // fullPage 截图时把固定侧边栏还原到文档顶部，避免重复/错位
      await page.addStyleTag({ content: "aside{position:absolute!important;top:0!important;height:auto!important;}" });
    }
    await page.screenshot({ path: path.join(OUT, name), fullPage });
    console.log("saved", name);
  }

  // 1. Mock 状态 / 未配置真实模型
  await page.goto(`${BASE}/settings`, { waitUntil: "networkidle" });
  await page.getByText("AI 模型服务").waitFor();
  await shot("01-settings-mock.png", true);

  // 2. DeepSeek 预设填入
  await page.getByRole("button", { name: "填入 DeepSeek 预设（deepseek-flash）" }).click();
  await page.getByLabel("API Base URL").fill("https://api.deepseek.com");
  await shot("02-deepseek-preset.png", true);

  // 3. 保存配置（使用不可达地址，避免真实调用；密钥为演示假值）
  await page.getByLabel("API Base URL").fill("http://127.0.0.1:9/v1");
  await page.getByLabel("API Key").fill(DEMO_KEY);
  await page.getByRole("button", { name: "保存配置" }).click();
  await page.getByText(/已保存：deepseek-flash/).waitFor();
  await shot("03-settings-configured.png", true);

  // 4. 连接测试失败（密钥不出现在页面中）
  await page.getByRole("button", { name: "测试连接" }).click();
  await page.getByText(/llm_http_error/).first().waitFor({ timeout: 30_000 });
  await shot("04-test-failed.png", true);

  // 5. 修改模型 → 连接测试结果待重新验证
  await page.getByLabel("模型名称").fill("deepseek-chat");
  await page.getByRole("button", { name: "保存配置" }).click();
  await page.getByText(/已保存：deepseek-chat/).waitFor();
  await page.getByText("模型或接口地址已变更，上次连接测试结果已失效，请重新测试。").waitFor();
  await shot("05-test-stale.png", true);

  // 6. 清除配置，回退 Mock
  await page.getByRole("button", { name: "清除配置" }).click();
  await page.getByText(/已清除网页配置/).waitFor();
  await shot("06-settings-cleared.png", true);

  await browser.close();
  console.log("stage 3.5 screenshots saved to", OUT);
}

main().catch((error) => {
  console.error(error);
  process.exit(1);
});

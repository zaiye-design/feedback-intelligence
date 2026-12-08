import { expect, test } from "@playwright/test";

const BASE = process.env.E2E_BASE_URL ?? "http://127.0.0.1:3202";
const SECRET = "sk-e2e-secret-cdef";

test.describe.configure({ mode: "serial" });

test("DeepSeek 预设、保存与密钥保护", async ({ page }) => {
  await page.goto(`${BASE}/settings`);

  await page.getByRole("button", { name: "填入 DeepSeek 预设（deepseek-flash）" }).click();
  await expect(page.getByLabel("API Base URL")).toHaveValue("https://api.deepseek.com");
  await expect(page.getByLabel("模型名称")).toHaveValue("deepseek-flash");

  // 使用不可达地址，避免自动化测试真实消耗额度
  await page.getByLabel("API Base URL").fill("http://127.0.0.1:9/v1");
  await page.getByLabel("API Key").fill(SECRET);
  await expect(page.getByLabel("API Key")).toHaveAttribute("type", "password");

  await page.getByRole("button", { name: "保存配置" }).click();
  await expect(page.getByText(/已保存：deepseek-flash/)).toBeVisible();
  await expect(page.getByText("已配置模型服务")).toBeVisible();
  await expect(page.getByText("sk-e***cdef").first()).toBeVisible();
  await expect(page.getByLabel("API Key")).toHaveValue("");

  const html = await page.content();
  expect(html).not.toContain(SECRET);

  const storage = await page.evaluate(() => ({
    local: JSON.stringify(localStorage),
    session: JSON.stringify(sessionStorage),
  }));
  expect(storage.local).not.toContain(SECRET);
  expect(storage.session).not.toContain(SECRET);
});

test("刷新页面后配置仍然存在", async ({ page }) => {
  await page.goto(`${BASE}/settings`);
  await expect(page.getByText("sk-e***cdef").first()).toBeVisible();
  await expect(page.getByLabel("模型名称")).toHaveValue("deepseek-flash");
  await expect(page.getByText("网页保存的配置（优先于环境变量）")).toBeVisible();
  await expect(page.locator("dd").filter({ hasText: "Windows DPAPI" })).toBeVisible();
});

test("连接测试失败信息不泄露密钥", async ({ page }) => {
  await page.goto(`${BASE}/settings`);
  await page.getByRole("button", { name: "测试连接" }).click();
  await expect(page.getByText("llm_http_error").first()).toBeVisible({ timeout: 30_000 });
  await expect(page.getByText(/上次连接测试失败|失败：/).first()).toBeVisible();
  const html = await page.content();
  expect(html).not.toContain(SECRET);
});

test("修改模型后连接测试结果标记为待重新验证", async ({ page }) => {
  await page.goto(`${BASE}/settings`);
  await page.getByLabel("模型名称").fill("deepseek-chat");
  await page.getByRole("button", { name: "保存配置" }).click();
  await expect(page.getByText(/已保存：deepseek-chat/)).toBeVisible();
  await expect(page.getByLabel("模型名称")).toHaveValue("deepseek-chat");
  await expect(page.getByText("模型或接口地址已变更，上次连接测试结果已失效，请重新测试。")).toBeVisible();
});

test("清除配置后回退到 Mock 模拟模式", async ({ page }) => {
  page.on("dialog", (dialog) => void dialog.accept());
  await page.goto(`${BASE}/settings`);
  await page.getByRole("button", { name: "清除配置" }).click();
  await expect(page.getByText(/已清除网页配置/)).toBeVisible();
  await expect(page.getByText("Mock 模拟模式（未连接真实模型）")).toBeVisible();
  await expect(page.getByLabel("API Key")).toHaveValue("");
  await expect(page.getByText("sk-e***cdef")).toHaveCount(0);
});

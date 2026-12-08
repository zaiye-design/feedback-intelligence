import path from "node:path";
import { expect, test } from "@playwright/test";

const CSV_PATH = path.join(__dirname, "fixtures", "e2e-feedback.csv");

function nav(page: import("@playwright/test").Page, name: string) {
  return page.getByRole("navigation", { name: "主导航" }).getByRole("link", { name, exact: true });
}

test.describe.configure({ mode: "serial" });

test("页面加载与导航切换", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "数据总览" })).toBeVisible();
  await expect(page.getByRole("navigation", { name: "主导航" })).toBeVisible();

  await nav(page, "用户反馈").click();
  await expect(page).toHaveURL(/\/feedback$/);
  await expect(page.getByRole("heading", { name: "用户反馈" })).toBeVisible();

  await nav(page, "数据导入").click();
  await expect(page).toHaveURL(/\/import$/);
  await expect(page.getByRole("heading", { name: "数据导入" })).toBeVisible();

  await nav(page, "设置").click();
  await expect(page).toHaveURL(/\/settings$/);
  await expect(page.getByRole("heading", { name: "设置" })).toBeVisible();
  await expect(page.getByText("服务状态")).toBeVisible();

  await nav(page, "数据总览").click();
  await expect(page).toHaveURL(/\/$/);
});

test("CSV 上传 → 预览 → 确认导入 → 结果展示", async ({ page }) => {
  await page.goto("/import");
  await page.setInputFiles('input[type="file"]', CSV_PATH);

  await expect(page.getByText("字段识别结果")).toBeVisible();
  await expect(page.getByText("第 6 行").first()).toBeVisible();
  await expect(page.getByText("缺少 Issue 编号").first()).toBeVisible();

  await expect(page.getByText("总行数").first()).toBeVisible();
  await expect(page.getByText("1 行异常数据")).toBeVisible();

  await page.getByText("2 行存在可自动处理的提示").click();
  await expect(page.getByText("文件内重复的 Issue 编号，仅导入第一条")).toBeVisible();

  const commitButton = page.getByRole("button", { name: /确认导入 \d+ 条/ });
  await expect(commitButton).toBeEnabled();
  await expect(commitButton).toContainText("确认导入 8 条");
  await commitButton.click();

  await expect(page.getByRole("heading", { name: "导入完成" })).toBeVisible();
  await expect(page.getByText(/新增 8 条，跳过 1 条，失败 1 条/)).toBeVisible();
  await expect(page.getByText("成功导入")).toBeVisible();
  await expect(page.getByText("跳过（重复）")).toBeVisible();
  await expect(page.getByText("失败（异常）")).toBeVisible();

  await expect(page.getByText("导入批次记录")).toBeVisible();
  await expect(page.getByText("e2e-feedback.csv").first()).toBeVisible();
});

test("反馈列表筛选与详情展示", async ({ page }) => {
  await page.goto("/feedback");
  await expect(page.getByRole("heading", { name: "用户反馈" })).toBeVisible();
  // 数据库中可能同时存在真实数据，这里只断言列表已渲染出分页信息。
  await expect(page.getByText(/第 1–\d+ 条，共 \d+ 条/)).toBeVisible();

  await page.getByLabel("标题搜索").fill("无法连接本地 Ollama 服务");
  await page.getByRole("button", { name: "查询" }).click();
  await expect(page).toHaveURL(/title=/);
  const target = page.getByRole("link", { name: "无法连接本地 Ollama 服务" }).first();
  await expect(target).toBeVisible();
  await expect(page.getByText("知识库导入 PDF 后无法检索")).toHaveCount(0);

  await target.click();
  await expect(page).toHaveURL(/\/feedback\/\d+$/);
  await expect(page.getByRole("heading", { name: "无法连接本地 Ollama 服务" })).toBeVisible();
  await expect(page.getByText("原始正文")).toBeVisible();
  await expect(page.getByText(/日志显示 ECONNREFUSED/).first()).toBeVisible();
  await expect(page.getByRole("link", { name: /GitHub 原始链接/ })).toBeVisible();
  await expect(page.getByText("#950001").first()).toBeVisible();
  await expect(page.getByText("e2e_user").first()).toBeVisible();
});

test("重复导入能够被识别", async ({ page }) => {
  await page.goto("/import");
  await page.setInputFiles('input[type="file"]', CSV_PATH);

  await expect(page.getByText("字段识别结果")).toBeVisible();
  await page.getByRole("button", { name: /行存在可自动处理的提示/ }).click();
  const commitButton = page.getByRole("button", { name: /确认导入 \d+ 条/ });
  await expect(commitButton).toBeDisabled();
  await expect(page.getByText("数据库中已存在该 Issue，将跳过").first()).toBeVisible();
  await expect(page.getByRole("button", { name: "重新选择" })).toBeVisible();
});

test("不存在的反馈返回 404", async ({ page }) => {
  const response = await page.goto("/feedback/99999999");
  expect(response?.status()).toBe(404);
  await expect(page.getByText("页面或反馈不存在")).toBeVisible();
});

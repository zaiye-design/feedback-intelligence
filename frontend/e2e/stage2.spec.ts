import { readFileSync } from "node:fs";
import path from "node:path";

import { expect, test } from "@playwright/test";

/**
 * Stage 2 端到端测试：AI 分析流程。
 *
 * 前置条件：后端以 LLM_PROVIDER=mock 启动（模拟模型），数据库可用。
 * 测试数据统一使用 960001-960003 编号与【S2】标题前缀，便于识别和清理。
 */

const API = "http://127.0.0.1:8103/api";
const FIXTURE = path.join(__dirname, "fixtures", "e2e-stage2.csv");
const TITLES = [
  "【S2】无法连接本地 Ollama 服务",
  "【S2】希望支持会话导出为 Markdown",
  "【S2】多问题反馈：界面卡顿且导出失败",
];

test.describe.configure({ mode: "serial" });

test.beforeAll(async ({ request }) => {
  const buffer = readFileSync(FIXTURE);
  const preview = await request.post(`${API}/import/preview`, {
    multipart: {
      file: { name: "e2e-stage2.csv", mimeType: "text/csv", buffer },
      source_name: "Cherry Studio",
    },
  });
  expect(preview.ok()).toBeTruthy();
  const previewBody = await preview.json();
  if (previewBody.summary.valid_rows === 3) {
    const commit = await request.post(`${API}/import/commit`, {
      data: {
        preview_id: previewBody.preview_id,
        source_name: "Cherry Studio",
        skip_invalid: true,
        skip_duplicates: true,
      },
    });
    expect(commit.ok()).toBeTruthy();
    const commitBody = await commit.json();
    expect(commitBody.imported).toBe(3);
  } else {
    expect(previewBody.summary.duplicate_in_database).toBe(3);
  }

  const listed = await request.get(`${API}/feedback?title=S2&page_size=20`);
  expect((await listed.json()).pagination.total).toBe(3);
});

test("模型配置状态与连接测试", async ({ page }) => {
  await page.goto("/settings");
  await expect(page.getByText("AI 模型服务")).toBeVisible();
  await expect(page.getByText("Mock 模拟模式（未连接真实模型）")).toBeVisible();
  await expect(page.getByText("mock-stage2")).toBeVisible();

  await page.getByRole("button", { name: "测试连接" }).click();
  await expect(page.getByText(/Mock 模式无需连接真实模型服务/)).toBeVisible();
});

test("批量 AI 分析显示进度并完成", async ({ page }) => {
  await page.goto("/feedback?title=S2");
  await expect(page.getByText("【S2】无法连接本地 Ollama 服务").first()).toBeVisible();

  for (const title of TITLES) {
    await page.getByLabel(`选择 ${title}`).check();
  }
  await expect(page.getByText(/已选择 3 条反馈/)).toBeVisible();
  await page.getByRole("button", { name: /批量 AI 分析（3）/ }).click();

  await expect(page.getByText(/任务 #\d+/).first()).toBeVisible();
  await expect(page.getByText(/已完成/).first()).toBeVisible({ timeout: 30_000 });
  await expect(page.getByText(/已分析 ·/).first()).toBeVisible({ timeout: 30_000 });
});

test("分析详情展示结构化结果并支持人工修改", async ({ page }) => {
  await page.goto("/feedback?title=多问题反馈");
  await page.getByRole("link", { name: "【S2】多问题反馈：界面卡顿且导出失败" }).click();
  await expect(page.getByRole("heading", { name: "AI 分析" })).toBeVisible();
  await page.getByRole("link", { name: /查看完整分析与审核/ }).click();

  await expect(page.getByRole("heading", { name: "核心问题" })).toBeVisible();
  await expect(page.getByRole("heading", { name: /问题拆分（\d+ 个问题单元）/ })).toBeVisible();
  await expect(page.getByRole("heading", { name: /原文证据（\d+ 条有效）/ })).toBeVisible();
  await expect(page.getByRole("heading", { name: "根因判断" })).toBeVisible();
  await expect(page.getByText("Mock 模拟结果")).toBeVisible();
  await expect(page.getByRole("heading", { name: "环境信息" })).toBeVisible();

  const core = page.getByLabel("核心问题");
  await core.fill("人工修正：界面卡顿与导出失败是两个独立问题");
  await page.getByRole("button", { name: "保存修改" }).click();
  await expect(page.getByText("已提交：保存修改")).toBeVisible();
  await expect(page.getByRole("textbox", { name: "核心问题" })).toHaveValue(
    "人工修正：界面卡顿与导出失败是两个独立问题",
  );
  await expect(
    page.locator("p").filter({ hasText: "人工修正：界面卡顿与导出失败是两个独立问题" }).first(),
  ).toBeVisible();
  await expect(page.getByText("审核记录")).toBeVisible();
});

test("按 AI 分析状态筛选", async ({ page }) => {
  await page.goto("/feedback?analysis_status=analyzed&title=S2");
  await expect(page.getByText(/第 1–3 条，共 3 条/)).toBeVisible();
  await page.goto("/feedback?analysis_status=none&title=多问题");
  await expect(page.getByText("没有匹配的反馈")).toBeVisible();
});

test("单条反馈 AI 分析", async ({ page }) => {
  await page.goto("/feedback?title=S2");
  const row = page.locator("tr", { hasText: "【S2】希望支持会话导出为 Markdown" });
  await row.getByRole("button", { name: "AI 分析" }).click();
  await expect(page.getByText(/分析任务 #\d+/)).toBeVisible({ timeout: 15_000 });
  await expect(page.getByText(/已完成/).first()).toBeVisible({ timeout: 30_000 });
  await expect(page.getByText(/已分析 ·/).first()).toBeVisible({ timeout: 30_000 });
  await expect(page.getByText(/第 1–3 条，共 3 条/)).toBeVisible();
});

test("分析历史保留多次记录", async ({ page }) => {
  await page.goto("/feedback?title=多问题反馈");
  await page.getByRole("link", { name: "【S2】多问题反馈：界面卡顿且导出失败" }).click();
  await page.getByRole("button", { name: "再次分析" }).click();
  await expect(page.getByText(/任务 #\d+/).first()).toBeVisible({ timeout: 15_000 });
  await expect(page.getByText(/共 2 次分析记录/)).toBeVisible({ timeout: 30_000 });
  await page.getByText("历史分析记录").click();
  await expect(page.getByText(/#\d+ · .* Mock 模拟/).first()).toBeVisible();
});

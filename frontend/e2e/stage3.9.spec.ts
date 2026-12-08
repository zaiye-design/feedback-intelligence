import { readFileSync } from "node:fs";
import path from "node:path";

import { expect, test } from "@playwright/test";

const API = "http://127.0.0.1:8103/api";
const FIXTURE = path.join(__dirname, "fixtures", "e2e-stage3.csv");

test.describe.configure({ mode: "serial" });

async function importFixture(request: import("@playwright/test").APIRequestContext) {
  const buffer = readFileSync(FIXTURE);
  const preview = await request.post(`${API}/import/preview`, {
    multipart: {
      file: { name: "e2e-stage3.csv", mimeType: "text/csv", buffer },
      source_name: "Cherry Studio",
    },
  });
  expect(preview.ok()).toBeTruthy();
  const body = await preview.json();
  if (body.summary.valid_rows > 0) {
    const commit = await request.post(`${API}/import/commit`, {
      data: {
        preview_id: body.preview_id,
        source_name: "Cherry Studio",
        skip_invalid: true,
        skip_duplicates: true,
      },
    });
    expect(commit.ok()).toBeTruthy();
  }
}

async function analyzeFixture(request: import("@playwright/test").APIRequestContext) {
  const items: Array<{ id: number; issue_number: number }> = [];
  for (let page = 1; page <= 20; page += 1) {
    const listed = await (await request.get(`${API}/feedback?page=${page}&page_size=100`)).json();
    items.push(...listed.items);
    if (page >= listed.pagination.total_pages) break;
  }
  const ids = items
    .filter((item) => item.issue_number >= 970001 && item.issue_number <= 970004)
    .map((item) => item.id);
  const response = await request.post(`${API}/analysis/runs`, { data: { feedback_ids: ids } });
  expect(response.status()).toBe(202);
  const runId = (await response.json()).id as number;
  for (let attempt = 0; attempt < 60; attempt += 1) {
    const detail = await (await request.get(`${API}/analysis/runs/${runId}`)).json();
    if (detail.status !== "queued" && detail.status !== "running") return detail;
    await new Promise((resolve) => setTimeout(resolve, 300));
  }
  throw new Error(`analysis run ${runId} did not finish`);
}

test.beforeAll(async ({ request }) => {
  await importFixture(request);
  await analyzeFixture(request);
  const sync = await request.post(`${API}/evaluations/cases/sync`, { data: {} });
  expect(sync.ok()).toBeTruthy();
});

test("评测总览与列表展示真实样本", async ({ page }) => {
  await page.goto("/evaluations");
  await expect(page.getByRole("heading", { name: "人工评测", level: 1 })).toBeVisible();
  await expect(page.getByText("评测样本", { exact: true }).first()).toBeVisible();
  await expect(page.getByText("#970001").first()).toBeVisible();
  await expect(page.getByText("待审核", { exact: true }).first()).toBeVisible();
});

test("评测详情展示原始反馈与 AI 分析结果", async ({ page }) => {
  await page.goto("/evaluations?issue_number=970001");
  await page.getByRole("link", { name: "开始评测" }).first().click();
  await page.waitForURL(/\/evaluations\/\d+/);

  await expect(page.getByRole("heading", { name: "原始反馈" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "AI 分析结果" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "人工评测", level: 2 })).toBeVisible();
  await expect(page.getByText("无法连接本地 Ollama 服务").first()).toBeVisible();
  // 单版本样本不显示版本对比
  await expect(page.getByRole("heading", { name: /历史版本对比/ })).toHaveCount(0);
});

test("保存人工评测后状态变为已审核", async ({ page }) => {
  await page.goto("/evaluations?issue_number=970001");
  await page.getByRole("link", { name: "开始评测" }).first().click();
  await page.waitForURL(/\/evaluations\/\d+/);

  await page.getByPlaceholder("填写姓名或代号").fill("e2e-reviewer");
  const pick = (group: string, option: string) =>
    page.getByRole("radiogroup", { name: group }).getByRole("radio", { name: option, exact: true }).click();

  await pick("分类正确性", "正确");
  await pick("任务性质正确性", "正确");
  await pick("子类型正确性", "正确");
  await pick("问题拆分质量", "拆分正确");
  await pick("证据质量（人工最终结论）", "证据偏弱");
  await pick("根因判断", "正确");
  await pick("信息完整度", "部分充分");
  await pick("总体评价", "通过但有瑕疵");

  await page.getByRole("button", { name: /保存人工评测/ }).click();
  await expect(page.getByText("人工评测已保存，本次结论计入统计。")).toBeVisible();
  await expect(page.getByText("已审核").first()).toBeVisible();

  await page.reload();
  await expect(page.getByText("已审核").first()).toBeVisible();
  await expect(page.getByText(/已存在人工评测（版本 1/)).toBeVisible();
});

test("修改人工评测保留版本与审核历史", async ({ page }) => {
  await page.goto("/evaluations?issue_number=970001");
  await page.getByRole("link", { name: "开始评测" }).first().click();
  await page.waitForURL(/\/evaluations\/\d+/);

  await page.getByRole("radiogroup", { name: "总体评价" }).getByRole("radio", { name: "不通过", exact: true }).click();
  await page.getByRole("checkbox", { name: "标记为 Badcase" }).check();
  await page.getByRole("button", { name: /保存人工评测修改/ }).click();
  await expect(page.getByText(/已存在人工评测（版本 2/)).toBeVisible();

  const history = page.getByText("审核历史");
  await expect(history).toBeVisible();
  await expect(page.getByText("修改人工评测").first()).toBeVisible();
});

test("统计只计已审核样本且 Badcase 可筛选", async ({ page }) => {
  await page.goto("/evaluations");
  await expect(page.getByText("人工通过率")).toBeVisible();
  await expect(page.getByText("数据不足").first()).toBeVisible();

  await page.goto("/evaluations?badcase=true");
  await expect(page.getByText("#970001").first()).toBeVisible();
});

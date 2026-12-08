import { readFileSync } from "node:fs";
import path from "node:path";

import { expect, test } from "@playwright/test";

const API = "http://127.0.0.1:8103/api";
const FIXTURE = path.join(__dirname, "fixtures", "e2e-stage310.csv");

test.describe.configure({ mode: "serial" });

async function importFixture(request: import("@playwright/test").APIRequestContext) {
  const buffer = readFileSync(FIXTURE);
  const preview = await request.post(`${API}/import/preview`, {
    multipart: {
      file: { name: "e2e-stage310.csv", mimeType: "text/csv", buffer },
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
    .filter((item) => item.issue_number >= 980001 && item.issue_number <= 980004)
    .map((item) => item.id);
  if (ids.length === 0) throw new Error("stage 3.10 fixture rows missing");
  const response = await request.post(`${API}/analysis/runs`, { data: { feedback_ids: ids } });
  expect(response.status()).toBe(202);
  const runId = (await response.json()).id as number;
  for (let attempt = 0; attempt < 80; attempt += 1) {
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

test("自动评测总览可以手动触发并展示进度", async ({ page, request }) => {
  await page.goto("/evaluations");
  await expect(page.getByText("LLM-as-a-Judge + 规则")).toBeVisible();
  await expect(page.getByText("可评测分析")).toBeVisible();

  await page.getByRole("button", { name: /开始自动评测/ }).click();
  await expect(page.getByText(/批次 #\d+/)).toBeVisible({ timeout: 20_000 });
  for (let attempt = 0; attempt < 80; attempt += 1) {
    const runs = await (await request.get(`${API}/auto-evaluations/runs?limit=1`)).json();
    const latest = runs.items?.[0];
    if (latest && latest.status !== "queued" && latest.status !== "running") break;
    await new Promise((resolve) => setTimeout(resolve, 500));
  }
  await expect(page.getByText("自动评测历史")).toBeVisible();
});

test("详情页按八个维度展示自动评测结果", async ({ page }) => {
  await page.goto("/evaluations?issue_number=980001");
  await page.getByRole("link", { name: "开始评测" }).first().click();
  await page.waitForURL(/\/evaluations\/\d+/);
  await expect(page.getByText("LLM-as-a-Judge + 规则")).toBeVisible();
  for (const label of [
    "分类正确性",
    "任务性质",
    "子类型",
    "问题拆分",
    "证据质量",
    "根因判断",
    "信息完整度",
    "总体评价",
  ]) {
    await expect(page.getByText(label, { exact: true }).first()).toBeVisible();
  }
  await expect(page.getByText(/规则层：引用逐字匹配/)).toBeVisible();
  await expect(page.getByText(/不是 Ground Truth/)).toBeVisible();
});

test("自动评测与人工评测分区展示", async ({ page }) => {
  await page.goto("/evaluations");
  await expect(page.getByRole("heading", { name: "人工评测", level: 1 })).toBeVisible();
  await expect(page.getByText("自动评测历史")).toBeVisible();
  await expect(page.getByText(/与人工评测分开存储/)).toBeVisible();
});

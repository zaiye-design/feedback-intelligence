import { readFileSync } from "node:fs";
import path from "node:path";

import { expect, test } from "@playwright/test";

const API = "http://127.0.0.1:8103/api";
const FIXTURE = path.join(__dirname, "fixtures", "e2e-stage3.csv");

test.describe.configure({ mode: "serial" });

async function startClusterRun(
  request: import("@playwright/test").APIRequestContext,
  threshold = 0.25,
) {
  const response = await request.post(`${API}/clusters/runs`, { data: { threshold } });
  expect(response.status()).toBe(202);
  const payload = await response.json();
  const runId = payload.run.id as number;
  for (let attempt = 0; attempt < 60; attempt += 1) {
    const detail = await request.get(`${API}/clusters/runs/${runId}`);
    const body = await detail.json();
    if (body.status !== "queued" && body.status !== "running") return body;
    await new Promise((resolve) => setTimeout(resolve, 400));
  }
  throw new Error(`cluster run ${runId} did not finish`);
}

async function proposedClusters(request: import("@playwright/test").APIRequestContext) {
  const response = await request.get(`${API}/clusters?status=proposed&page_size=50`);
  const body = await response.json();
  return body.items as Array<{ id: number; name: string; member_count: number }>;
}

async function importFixture(request: import("@playwright/test").APIRequestContext) {
  const buffer = readFileSync(FIXTURE);
  const preview = await request.post(`${API}/import/preview`, {
    multipart: {
      file: { name: "e2e-stage3.csv", mimeType: "text/csv", buffer },
      source_name: "Cherry Studio",
    },
  });
  expect(preview.ok()).toBeTruthy();
  const previewBody = await preview.json();
  if (previewBody.summary.valid_rows > 0) {
    const commit = await request.post(`${API}/import/commit`, {
      data: {
        preview_id: previewBody.preview_id,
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
    .filter((item) => item.issue_number >= 970001 && item.issue_number <= 970010)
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
  await startClusterRun(request);
});

test("聚类总览展示真实统计与最近任务", async ({ page }) => {
  await page.goto("/clusters");
  await expect(page.getByRole("heading", { name: "问题聚类", level: 1 })).toBeVisible();
  await expect(page.getByText("待审核候选组")).toBeVisible();
  await expect(page.getByText("涉及的 Issue")).toBeVisible();
  await expect(page.getByRole("heading", { name: "最近聚类任务" })).toBeVisible();
  await expect(page.getByRole("button", { name: "运行聚类" })).toBeVisible();
  const proposed = (await proposedClusters(page.request)).length;
  expect(proposed).toBeGreaterThanOrEqual(1);
});

test("候选列表默认只显示待审核聚类并支持筛选", async ({ page }) => {
  await page.goto("/clusters/candidates");
  await expect(page.getByRole("heading", { name: "聚类候选", level: 1 })).toBeVisible();
  const status = page.locator("select").first();
  await expect(status).toHaveValue("proposed");

  const search = page.getByPlaceholder("输入聚类名称关键词");
  await search.fill("Ollama");
  await page.getByRole("button", { name: "查询" }).click();
  await expect(page).toHaveURL(/search=Ollama/);
  await expect(page.getByText("ECONNREFUSED").first()).toBeVisible();
});

test("聚类详情展示成员、原文与相似点", async ({ page }) => {
  const items = await proposedClusters(page.request);
  const target = items[0];
  await page.goto(`/clusters/${target.id}`);
  await expect(page.getByRole("heading", { name: "关联成员", exact: false })).toBeVisible();
  await expect(page.getByText("相似点与差异点")).toBeVisible();
  await expect(page.getByText("操作历史")).toBeVisible();
  await expect(page.getByText("原文证据")).toBeVisible();
  await expect(page.getByText(/完全重复|同一问题|相关但不完全相同/).first()).toBeVisible();
  await expect(page.getByText("算法分数").first()).toBeVisible();
});

test("重命名、拆分与合并都会持久化并写入操作历史", async ({ page }) => {
  const items = await proposedClusters(page.request);
  const source = items[0];
  await page.goto(`/clusters/${source.id}`);

  await page.getByRole("button", { name: "编辑名称/摘要" }).click();
  const nameInput = page.locator("input").first();
  await nameInput.fill("E2E 重命名后的聚类");
  await page.getByRole("button", { name: "保存修改" }).click();
  await expect(page.getByText("已保存名称与摘要")).toBeVisible();
  await expect(page.getByRole("heading", { level: 1, name: "E2E 重命名后的聚类" })).toBeVisible();

  // split one member into a new proposed cluster
  await page.locator("tbody input[type=checkbox]").first().check();
  await page.getByRole("button", { name: /拆分选中成员/ }).click();
  await expect(page.getByText("已拆分为新的候选聚类")).toBeVisible();

  // merge this cluster into the other one（拆分后可用的目标聚类会变化，这里重新读取）
  const afterSplit = await proposedClusters(page.request);
  const target = afterSplit.find((cluster) => cluster.id !== source.id);
  expect(target, "至少应存在一个可合并的目标聚类").toBeTruthy();
  await page.goto(`/clusters/${source.id}`);
  await page.locator("label:has-text('合并到') select").selectOption(String(target!.id));
  await page.getByRole("button", { name: "合并", exact: true }).click();
  await expect(page).toHaveURL(new RegExp(`/clusters/${target!.id}`));

  const events = await (await page.request.get(`${API}/clusters/${target!.id}/events`)).json();
  const actions = events.items.map((event: { action: string }) => event.action);
  expect(actions).toContain("merge_in");
});

test("确认与拒绝聚类会改变状态并记录历史", async ({ page }) => {
  // 重新运行聚类；若算法只生成一个候选，则拆分出一个候选，保证确认/拒绝各有对象
  await startClusterRun(page.request);
  let items = await proposedClusters(page.request);
  expect(items.length).toBeGreaterThanOrEqual(1);
  if (items.length < 2) {
    const detail = await (await page.request.get(`${API}/clusters/${items[0].id}`)).json();
    const membershipId = detail.members[0].id as number;
    const split = await page.request.post(`${API}/clusters/${items[0].id}/split`, {
      data: {
        membership_ids: [membershipId],
        name: "E2E 拆分候选",
        reason: "E2E 准备第二个候选聚类",
      },
    });
    expect(split.ok()).toBeTruthy();
    items = await proposedClusters(page.request);
  }
  expect(items.length).toBeGreaterThanOrEqual(2);
  const cluster = items[0];

  await page.goto(`/clusters/${cluster.id}`);
  await page.getByRole("button", { name: "确认聚类" }).click();
  await expect(page.getByText("已确认该聚类")).toBeVisible();
  await expect(page.getByText("已确认").first()).toBeVisible();

  const others = (await proposedClusters(page.request)).filter((item) => item.id !== cluster.id);
  expect(others.length).toBeGreaterThanOrEqual(1);
  const rejected = others[0];
  page.once("dialog", (dialog) => dialog.accept("E2E：成员不属于同一问题"));
  await page.goto(`/clusters/${rejected.id}`);
  await page.getByRole("button", { name: "拒绝聚类" }).click();
  await expect(page.getByText("已拒绝该聚类")).toBeVisible();
  const events = await (await page.request.get(`${API}/clusters/${rejected.id}/events`)).json();
  expect(events.items.some((event: { action: string }) => event.action === "reject")).toBeTruthy();
});

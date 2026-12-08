import { execFileSync } from "node:child_process";
import { mkdirSync, readFileSync } from "node:fs";
import path from "node:path";
import { chromium } from "@playwright/test";

const BASE = process.env.BASE_URL ?? "http://127.0.0.1:3202";
const API = process.env.API_URL ?? "http://127.0.0.1:8103/api";
const OUT = path.resolve("..", "artifacts", "stage-3");
const FIXTURE = path.resolve("e2e", "fixtures", "e2e-stage3.csv");
const PYTHON = path.resolve("..", "backend", ".venv", "Scripts", "python.exe");

async function api(pathname, options = {}) {
  const response = await fetch(`${API}${pathname}`, options);
  if (!response.ok) throw new Error(`${pathname} -> ${response.status}: ${await response.text()}`);
  return response.json();
}

async function waitRun(pathname, id) {
  for (let attempt = 0; attempt < 80; attempt += 1) {
    const body = await api(`${pathname}/${id}`);
    if (body.status !== "queued" && body.status !== "running") return body;
    await new Promise((resolve) => setTimeout(resolve, 300));
  }
  throw new Error(`run ${id} timeout`);
}

async function seed() {
  execFileSync(PYTHON, ["scripts/clean_test_data.py", "--e2e-reset"], {
    cwd: path.resolve("..", "backend"),
    stdio: "inherit",
  });
  const buffer = readFileSync(FIXTURE);
  const form = new FormData();
  form.append("file", new Blob([buffer], { type: "text/csv" }), "e2e-stage3.csv");
  form.append("source_name", "Cherry Studio");
  const preview = await api("/import/preview", { method: "POST", body: form });
  await api("/import/commit", {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({
      preview_id: preview.preview_id,
      source_name: "Cherry Studio",
      skip_invalid: true,
      skip_duplicates: true,
    }),
  });
  const listed = await api("/feedback?page_size=100");
  const ids = listed.items
    .filter((item) => item.issue_number >= 960001 && item.issue_number <= 960010)
    .map((item) => item.id);
  const run = await fetch(`${API}/analysis/runs`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ feedback_ids: ids }),
  }).then((response) => response.json());
  await waitRun("/analysis/runs", run.id);
  const cluster = await fetch(`${API}/clusters/runs`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ threshold: 0.3, min_cluster_size: 2 }),
  }).then((response) => response.json());
  await waitRun("/clusters/runs", cluster.run.id);
}

async function main() {
  mkdirSync(OUT, { recursive: true });
  await seed();
  const browser = await chromium.launch({ channel: "chrome", headless: true });
  const page = await browser.newPage({ viewport: { width: 1440, height: 900 }, locale: "zh-CN" });

  async function shot(name, fullPage = false) {
    await page.waitForLoadState("networkidle");
    await page.screenshot({ path: path.join(OUT, name), fullPage });
    console.log("saved", name);
  }

  async function detailId(index = 0) {
    const body = await (await fetch(`${API}/clusters?status=proposed&page_size=50`)).json();
    return body.items[index].id;
  }

  await page.goto(`${BASE}/clusters`, { waitUntil: "networkidle" });
  await shot("01-cluster-overview.png");

  await page.goto(`${BASE}/clusters/candidates`, { waitUntil: "networkidle" });
  await shot("02-cluster-candidates.png");

  const first = await detailId(0);
  await page.goto(`${BASE}/clusters/${first}`, { waitUntil: "networkidle" });
  await shot("03-cluster-detail.png", true);

  await page.getByRole("button", { name: "确认聚类" }).click();
  await page.getByText("已确认该聚类").waitFor();
  await shot("04-cluster-confirmed.png", true);

  await page.goto(`${BASE}/clusters`, { waitUntil: "networkidle" });
  await shot("05-cluster-overview-confirmed.png");

  await browser.close();
}

main().catch((error) => {
  console.error(error);
  process.exit(1);
});

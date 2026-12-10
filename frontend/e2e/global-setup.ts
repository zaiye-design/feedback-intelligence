import { execFileSync } from "node:child_process";
import path from "node:path";

const API = "http://127.0.0.1:8103/api";
const TEST_DATABASE = "feedback_intelligence_release_e2e";
const TEST_DATABASE_URL =
  process.env.E2E_DATABASE_URL ||
  "postgresql+psycopg2://feedback:feedback_local_dev@127.0.0.1:5435/feedback_intelligence_release_e2e";

export default async function globalSetup() {
  const target = new URL(TEST_DATABASE_URL);
  if (
    (process.env.E2E_DATABASE_NAME && process.env.E2E_DATABASE_NAME !== TEST_DATABASE) ||
    target.pathname !== `/${TEST_DATABASE}` ||
    !["127.0.0.1", "localhost", "[::1]"].includes(target.hostname) ||
    !target.port || target.port === "5434" || target.search
  ) {
    throw new Error("拒绝运行 E2E：连接目标必须为发布副本的本地 E2E 测试数据库");
  }
  const healthResponse = await fetch(`${API}/health`);
  if (!healthResponse.ok) {
    throw new Error(`后端不可用（${API}/health 返回 ${healthResponse.status}），请先启动后端`);
  }
  const health = (await healthResponse.json()) as { database_name?: string | null; database_cluster?: string | null };
  if (health.database_cluster !== "feedback_intelligence_release") {
    throw new Error("拒绝运行 E2E：API 未连接发布副本的 PostgreSQL 实例");
  }
  if (health.database_name !== TEST_DATABASE) {
    throw new Error(
      `拒绝运行 E2E：后端当前连接的数据库是 ${health.database_name ?? "未知"}，` +
        `只有 ${TEST_DATABASE} 才允许运行。请先将后端切到独立测试库后再运行。`,
    );
  }

  const backendDir = path.resolve(__dirname, "..", "..", "backend");
  const python =
    process.env.E2E_PYTHON || path.join(backendDir, ".venv", "Scripts", "python.exe");
  execFileSync(python, ["scripts/clean_test_data.py", "--e2e-reset", "--force"], {
    cwd: backendDir,
    stdio: "inherit",
    env: { ...process.env, DATABASE_URL: TEST_DATABASE_URL },
  });
}

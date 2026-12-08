import { execFileSync } from "node:child_process";
import path from "node:path";

const API = "http://127.0.0.1:8103/api";
const TEST_DATABASE =
  process.env.E2E_DATABASE_NAME || "feedback_intelligence_release_test";
const TEST_DATABASE_URL =
  process.env.E2E_DATABASE_URL ||
  "postgresql+psycopg2://feedback:feedback_local_dev@127.0.0.1:5435/feedback_intelligence_release_test";

/**
 * Playwright 全局初始化。
 *
 * 安全检查（Stage 3.6 事故后新增）：E2E 用例会写入测试反馈、运行 Mock 分析、
 * 保存/清除模型配置。这些操作绝不能落在真实数据库上，否则会覆盖用户通过网页
 * 保存的 DeepSeek API Key。
 *
 * 判断依据是后端 /api/health 返回的真实库名：只有连接到 feedback_intelligence_test
 * 才允许运行；否则直接拒绝，而不是“清理”真实数据。
 */
export default async function globalSetup() {
  const healthResponse = await fetch(`${API}/health`);
  if (!healthResponse.ok) {
    throw new Error(`后端不可用（${API}/health 返回 ${healthResponse.status}），请先启动后端`);
  }
  const health = (await healthResponse.json()) as { database_name?: string | null };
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

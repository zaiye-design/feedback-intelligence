import { describe, expect, it } from "vitest";
import { ApiRequestError, buildQuery, safeRequest } from "@/lib/api";

describe("buildQuery", () => {
  it("serializes defined parameters and keeps Chinese characters", () => {
    expect(buildQuery({ page: 2, title: "连接失败" })).toBe(
      `?page=2&title=${encodeURIComponent("连接失败")}`,
    );
  });

  it("drops empty values", () => {
    expect(buildQuery({ page: 1, title: "", state: undefined, source: null })).toBe("?page=1");
  });

  it("returns empty string when nothing is set", () => {
    expect(buildQuery({})).toBe("");
  });
});

describe("ApiRequestError", () => {
  it("keeps status and code for callers", () => {
    const error = new ApiRequestError("反馈不存在", 404, "feedback_not_found");
    expect(error.message).toBe("反馈不存在");
    expect(error.status).toBe(404);
    expect(error.code).toBe("feedback_not_found");
    expect(error.name).toBe("ApiRequestError");
  });
});

describe("safeRequest", () => {
  it("wraps successful results", async () => {
    await expect(safeRequest(async () => 42)).resolves.toEqual({ ok: true, data: 42 });
  });

  it("turns API errors into an error result", async () => {
    const result = await safeRequest(async () => {
      throw new ApiRequestError("无法连接后端服务", 0, "backend_unreachable");
    });
    expect(result).toEqual({ ok: false, error: "无法连接后端服务", code: "backend_unreachable" });
  });

  it("hides unexpected error details", async () => {
    const result = await safeRequest(async () => {
      throw new Error("boom");
    });
    expect(result).toEqual({ ok: false, error: "服务暂时不可用，请稍后重试" });
  });
});

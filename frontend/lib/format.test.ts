import { describe, expect, it } from "vitest";
import {
  batchStatusLabel,
  formatDateTime,
  formatFileSize,
  formatNumber,
  stateBadgeClass,
  stateLabel,
} from "@/lib/format";

describe("format helpers", () => {
  it("formats ISO timestamps in zh-CN style", () => {
    expect(formatDateTime("2024-05-01T10:00:00+08:00")).toMatch(/2024\/05\/01/);
  });

  it("returns placeholder for empty or invalid dates", () => {
    expect(formatDateTime(null)).toBe("—");
    expect(formatDateTime(undefined)).toBe("—");
    expect(formatDateTime("not-a-date")).toBe("—");
  });

  it("formats numbers with grouping", () => {
    expect(formatNumber(12345)).toBe("12,345");
    expect(formatNumber(null)).toBe("0");
  });

  it("formats file sizes", () => {
    expect(formatFileSize(0)).toBe("0 B");
    expect(formatFileSize(512)).toBe("512 B");
    expect(formatFileSize(2581)).toBe("2.5 KB");
    expect(formatFileSize(2 * 1024 * 1024)).toBe("2.0 MB");
  });

  it("maps issue states to Chinese labels", () => {
    expect(stateLabel("open")).toBe("开放");
    expect(stateLabel("closed")).toBe("已关闭");
    expect(stateLabel("other")).toBe("other");
  });

  it("gives different badge classes to open and closed issues", () => {
    expect(stateBadgeClass("open")).toContain("emerald");
    expect(stateBadgeClass("closed")).toContain("slate");
  });

  it("maps batch statuses to Chinese labels", () => {
    expect(batchStatusLabel("completed")).toBe("已完成");
    expect(batchStatusLabel("failed")).toBe("失败");
    expect(batchStatusLabel("weird")).toBe("weird");
  });
});

import { describe, expect, it } from "vitest";

import { verdictLabel } from "./evaluation-format";

import {
  analysisStatusLabel,
  completenessClass,
  evidenceStatusLabel,
  feedbackTypeClass,
  percent,
  providerLabel,
  reviewStatusLabel,
  rootCauseLabel,
  runStatusLabel,
} from "@/lib/analysis-format";

describe("analysis status labels", () => {
  it("maps analysis statuses to Chinese labels", () => {
    expect(analysisStatusLabel("success")).toBe("已分析");
    expect(analysisStatusLabel("failed")).toBe("分析失败");
    expect(analysisStatusLabel("queued")).toBe("排队中");
    expect(analysisStatusLabel("running")).toBe("分析中");
  });

  it("falls back for unknown or empty status", () => {
    expect(analysisStatusLabel(null)).toBe("未分析");
    expect(analysisStatusLabel("mystery")).toBe("mystery");
  });

  it("maps run statuses", () => {
    expect(runStatusLabel("completed")).toBe("已完成");
    expect(runStatusLabel("partial")).toBe("部分完成");
    expect(runStatusLabel("interrupted")).toBe("已中断");
  });
});

describe("review and evidence labels", () => {
  it("maps review statuses", () => {
    expect(reviewStatusLabel("pending")).toBe("待审核");
    expect(reviewStatusLabel("confirmed")).toBe("已确认");
    expect(reviewStatusLabel("modified")).toBe("已修改");
    expect(reviewStatusLabel("rejected")).toBe("已拒绝");
    expect(reviewStatusLabel("needs_recheck")).toBe("需复核");
  });

  it("maps evidence validation statuses", () => {
    expect(evidenceStatusLabel("valid")).toBe("证据有效");
    expect(evidenceStatusLabel("partial")).toBe("部分有效");
    expect(evidenceStatusLabel("invalid")).toBe("证据无效");
    expect(evidenceStatusLabel("insufficient")).toBe("证据不足");
  });
});

describe("root cause and completeness", () => {
  it("distinguishes confirmed facts from hypotheses", () => {
    expect(rootCauseLabel("confirmed_fact")).toBe("已确认事实");
    expect(rootCauseLabel("possible_cause")).toBe("可能原因");
    expect(rootCauseLabel("hypothesis")).toBe("待验证假设");
    expect(rootCauseLabel("undetermined")).toBe("尚未确定");
  });

  it("keeps unknown root cause categories distinguishable", () => {
    expect(rootCauseLabel("confirmed_fact")).not.toBe(rootCauseLabel("hypothesis"));
  });

  it("maps completeness to badge styles", () => {
    expect(completenessClass("充分")).toContain("emerald");
    expect(completenessClass("不足")).toContain("red");
    expect(completenessClass("部分充分")).toContain("amber");
  });
});

describe("provider and type helpers", () => {
  it("labels mock provider explicitly", () => {
    expect(providerLabel("mock")).toBe("Mock 模拟");
    expect(providerLabel("openai_compat", true)).toBe("Mock 模拟");
    expect(providerLabel("openai_compat")).toBe("OpenAI 兼容");
  });

  it("gives each feedback type a distinct badge colour", () => {
    const classes = ["Bug", "功能需求", "性能问题", "交互体验", "兼容性问题"].map((item) =>
      feedbackTypeClass(item),
    );
    expect(new Set(classes).size).toBe(classes.length);
  });

  it("computes progress percent safely", () => {
    expect(percent(3, 4)).toBe(75);
    expect(percent(0, 0)).toBe(0);
    expect(percent(5, 2)).toBe(100);
  });
});

import { evidenceQualityClass, evidenceQualityLabel, natureLabel } from "./analysis-format";

describe("Stage 3.7 taxonomy helpers", () => {
  it("renders task nature in Chinese", () => {
    expect(natureLabel("internal_audit")).toBe("内部审计");
    expect(natureLabel("product_feedback")).toBe("产品反馈");
    expect(natureLabel(null)).toBe("未判断");
  });

  it("labels evidence quality without hiding weak evidence", () => {
    expect(evidenceQualityLabel("strong")).toBe("证据充分");
    expect(evidenceQualityLabel("weak")).toBe("证据偏弱");
    expect(evidenceQualityLabel("insufficient")).toBe("证据不足");
    expect(evidenceQualityLabel(undefined)).toBe("未评估");
  });

  it("uses a warning style for weak evidence", () => {
    expect(evidenceQualityClass("weak")).toContain("amber");
    expect(evidenceQualityClass("strong")).toContain("emerald");
  });
});

describe("calibration labels (Stage 3.11)", () => {
  it("renders not_evaluable as 不可评价", () => {
    expect(verdictLabel("not_evaluable")).toBe("不可评价");
  });

  it("keeps legacy verdict labels intact", () => {
    expect(verdictLabel("partially_correct")).toBe("部分正确");
    expect(verdictLabel("pass_with_issues")).toBe("通过但有瑕疵");
  });
});

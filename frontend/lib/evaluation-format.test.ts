import { describe, expect, it } from "vitest";
import { problemUnitCountLabel } from "./evaluation-format";
import type { ProblemUnit } from "./types";

const unit: ProblemUnit = {
  name: "合成问题", description: "", user_scenario: null, actual_behavior: null,
  expected_behavior: null, evidence_quote_indexes: [], confidence: "medium",
};

describe("problemUnitCountLabel", () => {
  it("distinguishes missing detail from an empty list", () => {
    expect(problemUnitCountLabel({ structured_result: {} })).toBe("未提供");
    expect(problemUnitCountLabel({ structured_result: { problem_units: [] } })).toBe("0 个问题单元");
  });

  it.each([1, 3])("counts %i units when the API count is missing", (count) => {
    const problem_units = Array.from({ length: count }, () => unit);
    expect(problemUnitCountLabel({ structured_result: { problem_units } })).toBe(`${count} 个问题单元`);
  });

  it("keeps an explicit server count of zero", () => {
    expect(problemUnitCountLabel({ problem_unit_count: 0, structured_result: null })).toBe("0 个问题单元");
  });
});

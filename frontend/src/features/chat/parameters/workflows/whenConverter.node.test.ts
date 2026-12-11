import { describe, expect, it } from "vitest";
import { createInvalidPayload } from "@/test/utils/raw-boundary";
import type { JsonLogicExpression } from "../../automation/types";
import { jsonLogicToRuleGroup, ruleGroupToJsonLogic } from "./whenConverter";

describe("whenConverter", () => {
  describe("jsonLogicToRuleGroup", () => {
    it("converts true to empty rule group", () => {
      const result = jsonLogicToRuleGroup(true);
      expect(result.rules).toHaveLength(0);
      expect(result.combinator).toBe("and");
    });

    it("converts simple equality expression", () => {
      const expr: JsonLogicExpression = { "==": [{ var: "chat.selected_model" }, "gpt-4"] };
      const result = jsonLogicToRuleGroup(expr);
      expect(result.rules.length).toBeGreaterThan(0);
    });

    it("falls back to empty group on invalid expression", () => {
      // An expression with unknown structure that might fail parsing
      const result = jsonLogicToRuleGroup(createInvalidPayload<JsonLogicExpression>(null));
      expect(result.rules).toHaveLength(0);
    });
  });

  describe("ruleGroupToJsonLogic", () => {
    it("converts empty group to true", () => {
      const result = ruleGroupToJsonLogic({ combinator: "and", rules: [] });
      expect(result).toBe(true);
    });

    it("round-trips simple equality expression", () => {
      const expr: JsonLogicExpression = { "==": [{ var: "chat.selected_model" }, "gpt-4"] };
      const ruleGroup = jsonLogicToRuleGroup(expr);
      const backExpr = ruleGroupToJsonLogic(ruleGroup);
      // Should produce a JsonLogic object (not true)
      expect(typeof backExpr).toBe("object");
    });
  });

  describe("round-trip: true (empty group)", () => {
    it("true -> empty group -> true", () => {
      const ruleGroup = jsonLogicToRuleGroup(true);
      const back = ruleGroupToJsonLogic(ruleGroup);
      expect(back).toBe(true);
    });
  });
});

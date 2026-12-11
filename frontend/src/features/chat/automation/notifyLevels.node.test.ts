import { describe, expect, it } from "vitest";
import { parseWorkflowNotificationLevel } from "./notifyLevels";

describe("parseWorkflowNotificationLevel", () => {
  it.each(["info", "warning", "error"] as const)("accepts %s", (level) => {
    expect(parseWorkflowNotificationLevel(level)).toBe(level);
  });

  it.each(["success", "debug", "", null, 42, undefined])("rejects %s", (level) => {
    expect(parseWorkflowNotificationLevel(level)).toBeNull();
  });
});

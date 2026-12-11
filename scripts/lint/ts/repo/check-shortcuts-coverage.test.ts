import { describe, expect, it } from "vitest";
import { validateShortcutCoverage } from "./check-shortcuts-coverage";

const constantsContent = `
export const CHAT_SHORTCUT_DEFINITIONS = [];
export const GLOBAL_SEARCH_SHORTCUT = {};
export const CHAT_SHORTCUT_DISPLAY_ONLY = [];
`;

const validDialogContent = `
import {
  CHAT_SHORTCUT_DEFINITIONS,
  CHAT_SHORTCUT_DISPLAY_ONLY,
  GLOBAL_SEARCH_SHORTCUT,
} from "@/constants/chatShortcuts";

const definitionList = useMemo(
  () => [...CHAT_SHORTCUT_DEFINITIONS, GLOBAL_SEARCH_SHORTCUT, ...CHAT_SHORTCUT_DISPLAY_ONLY],
  [],
);

const displayShortcuts = useMemo(
  () => definitionList.map((definition) => ({
    keys: definition.variants.map((variant) => variant.keys),
    description: t(definition.descriptionKey),
  })),
  [definitionList, t],
);
`;

describe("check-shortcuts-coverage", () => {
  it("passes when dialog uses all required shortcut sources", () => {
    const issues = validateShortcutCoverage(validDialogContent, constantsContent);
    expect(issues).toHaveLength(0);
  });

  it("fails when required import is missing", () => {
    const brokenDialogContent = validDialogContent.replace("CHAT_SHORTCUT_DISPLAY_ONLY,", "");
    const issues = validateShortcutCoverage(brokenDialogContent, constantsContent);
    expect(issues.some((issue) => issue.message.includes("required shortcut import"))).toBe(true);
  });

  it("fails when definitionList omits a required source", () => {
    const brokenDialogContent = validDialogContent.replace(", ...CHAT_SHORTCUT_DISPLAY_ONLY", "");
    const issues = validateShortcutCoverage(brokenDialogContent, constantsContent);
    expect(issues.some((issue) => issue.message.includes("definitionList is missing"))).toBe(true);
  });

  it("fails when displayShortcuts is not built from definitionList.map", () => {
    const brokenDialogContent = validDialogContent.replace("definitionList.map", "otherList.map");
    const issues = validateShortcutCoverage(brokenDialogContent, constantsContent);
    expect(issues.some((issue) => issue.message.includes("displayShortcuts must be built"))).toBe(true);
  });

  it("fails when constants export is missing", () => {
    const brokenConstants = `
export const CHAT_SHORTCUT_DEFINITIONS = [];
export const GLOBAL_SEARCH_SHORTCUT = {};
`;
    const issues = validateShortcutCoverage(validDialogContent, brokenConstants);
    expect(issues.some((issue) => issue.message.includes("Missing export in chatShortcuts.ts"))).toBe(true);
  });
});

import { describe, expect, it } from "vitest";
import { collectTranslationReferences, markPatternKeysAsUsed } from "./translation-helpers.js";

describe("collectTranslationReferences", () => {
  it("collects nested references, tracks resolved keys, and reports missing ones", () => {
    const nestedMessage = "$t(common.exists) + $t(common.missing)";
    const nestedTitle = "$t(common.other)";
    const resolvedStatus = '$t("status.active")';
    const missingStatus = '$t("status.inactive")';
    const nestedArrayReference = "$t('common.exists')";

    const translations = {
      common: {
        exists: "Hello",
        other: "Other",
      },
      nested: {
        message: nestedMessage,
        sections: [
          {
            title: nestedTitle,
            actions: [resolvedStatus, missingStatus],
          },
          nestedArrayReference,
        ],
      },
      status: {
        active: "Active",
      },
    };

    const { issues, referencedKeys, totalReferences, totalResolvedReferences } =
      collectTranslationReferences(translations);

    expect(totalReferences).toBe(6);
    expect(totalResolvedReferences).toBe(4);
    expect(Array.from(referencedKeys)).toEqual(["common.exists", "common.other", "status.active"]);
    expect(issues).toEqual([
      {
        key: "nested.message",
        reference: "common.missing",
        value: nestedMessage,
      },
      {
        key: "nested.sections[0].actions[1]",
        reference: "status.inactive",
        value: missingStatus,
      },
    ]);
  });
});

describe("markPatternKeysAsUsed", () => {
  it("marks all keys starting with pattern as used", () => {
    const translations = {
      error: {
        validation: {
          required: "Required",
          invalid: "Invalid",
        },
        network: {
          timeout: "Timeout",
          offline: "Offline",
        },
      },
      common: {
        save: "Save",
      },
    };

    const usedKeySet = new Set<string>();
    markPatternKeysAsUsed("error.validation", translations, usedKeySet);

    expect(Array.from(usedKeySet).sort()).toEqual(["error.validation.invalid", "error.validation.required"]);
  });

  it("marks all keys under deeply nested pattern", () => {
    const translations = {
      models: {
        gpt4: {
          name: "GPT-4",
          description: "Advanced model",
          variants: {
            turbo: "Turbo",
            standard: "Standard",
          },
        },
        gpt3: {
          name: "GPT-3",
        },
      },
    };

    const usedKeySet = new Set<string>();
    markPatternKeysAsUsed("models.gpt4.variants", translations, usedKeySet);

    expect(Array.from(usedKeySet).sort()).toEqual(["models.gpt4.variants.standard", "models.gpt4.variants.turbo"]);
  });

  it("does not mark keys that do not match pattern", () => {
    const translations = {
      error: {
        validation: "Validation error",
        network: "Network error",
      },
      warning: {
        validation: "Validation warning",
      },
    };

    const usedKeySet = new Set<string>();
    markPatternKeysAsUsed("error.validation", translations, usedKeySet);

    expect(Array.from(usedKeySet)).toEqual(["error.validation"]);
    expect(usedKeySet.has("error.network")).toBe(false);
    expect(usedKeySet.has("warning.validation")).toBe(false);
  });

  it("handles empty translations object", () => {
    const translations = {};
    const usedKeySet = new Set<string>();

    markPatternKeysAsUsed("any.pattern", translations, usedKeySet);

    expect(usedKeySet.size).toBe(0);
  });

  it("accumulates keys when called multiple times with different patterns", () => {
    const translations = {
      error: {
        validation: "Error validation",
        network: "Error network",
      },
      warning: {
        validation: "Warning validation",
      },
    };

    const usedKeySet = new Set<string>();
    markPatternKeysAsUsed("error", translations, usedKeySet);
    markPatternKeysAsUsed("warning.validation", translations, usedKeySet);

    expect(Array.from(usedKeySet).sort()).toEqual(["error.network", "error.validation", "warning.validation"]);
  });

  it("handles pattern with exact match", () => {
    const translations = {
      exact: {
        match: "Exact match",
      },
      exactOther: "Other",
    };

    const usedKeySet = new Set<string>();
    markPatternKeysAsUsed("exact.match", translations, usedKeySet);

    expect(Array.from(usedKeySet)).toEqual(["exact.match"]);
    expect(usedKeySet.has("exactOther")).toBe(false);
  });
});

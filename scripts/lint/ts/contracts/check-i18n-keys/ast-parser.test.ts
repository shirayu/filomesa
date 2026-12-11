import * as tsEstree from "@typescript-eslint/typescript-estree";
import { describe, expect, it, vi } from "vitest";
import { DYNAMIC_EXPRESSION_PREFIX, extractKeysFromContent, type PropertyKeyUsage } from "./ast-parser.js";
import {
  addDynamicKeyReferences,
  findMissingPropertyKeys,
  type TranslationUsage,
  validateDynamicKey,
} from "./key-validator.js";

const translations = {
  chat: {
    roles: {
      user: "User",
      assistant: "Assistant",
    },
    parameters: {
      seedPlaceholder: "Seed placeholder",
    },
  },
};

describe("check-i18n-keys dynamic expression handling", () => {
  it("collects property key literals and captures dynamic t() usage", () => {
    const code = `
      const CHAT_ROLE_OPTIONS = { user: { labelKey: "chat.roles.user" } };
      function Component({ selectedRole }) { return t(CHAT_ROLE_OPTIONS[selectedRole].labelKey); }
    `;

    const extraction = extractKeysFromContent(code, "Component.tsx");
    const labelKeys = extraction.propertyKeyValues.get("labelKey")?.map((usage) => usage.key);
    const dynamicUsage = extraction.usages.find((usage) => usage.key.startsWith(DYNAMIC_EXPRESSION_PREFIX));

    expect(labelKeys).toEqual(["chat.roles.user"]);
    expect(dynamicUsage?.isDynamic).toBe(true);
    expect(dynamicUsage?.key).toContain("labelKey");
  });

  it("treats dynamic expressions as valid when property values provide candidates", () => {
    const propertyKeyValues = new Map<string, PropertyKeyUsage[]>([
      ["labelKey", [{ key: "chat.roles.user", file: "Component.tsx", line: 1, column: 1 }]],
    ]);
    const result = validateDynamicKey(
      `${DYNAMIC_EXPRESSION_PREFIX}CHAT_ROLE_OPTIONS[selectedRole].labelKey`,
      translations,
      propertyKeyValues,
    );

    expect(result).toBe(false);
  });

  it("marks dynamic expressions as missing when no property values are available", () => {
    const result = validateDynamicKey(
      `${DYNAMIC_EXPRESSION_PREFIX}config.labelKey`,
      translations,
      new Map<string, PropertyKeyUsage[]>(),
    );

    expect(result).toBe(true);
  });

  it("detects missing translations in dynamic expressions using property candidates", () => {
    const translationsWithoutUserNoGen = {
      chat: {
        roles: {
          user: "User",
        },
      },
    };
    const propertyKeyValues = new Map<string, PropertyKeyUsage[]>([
      [
        "labelKey",
        [
          { key: "chat.roles.user", file: "Component.tsx", line: 1, column: 1 },
          { key: "chat.roles.userNoGeneration", file: "Component.tsx", line: 1, column: 1 },
        ],
      ],
    ]);
    const result = validateDynamicKey(
      `${DYNAMIC_EXPRESSION_PREFIX}CHAT_ROLE_OPTIONS[selectedRole].labelKey`,
      translationsWithoutUserNoGen satisfies Record<string, unknown>,
      propertyKeyValues,
    );

    const missing = findMissingPropertyKeys(
      propertyKeyValues,
      translationsWithoutUserNoGen satisfies Record<string, unknown>,
    );

    expect(result).toBe(false);
    expect(missing.map((usage) => usage.key)).toContain("chat.roles.userNoGeneration");
  });

  it("adds collected property values to used keys to avoid false unused reports", () => {
    const propertyKeyValues = new Map<string, PropertyKeyUsage[]>([
      ["labelKey", [{ key: "chat.roles.assistant", file: "Component.tsx", line: 1, column: 1 }]],
      ["placeholder", [{ key: "chat.parameters.seedPlaceholder", file: "Component.tsx", line: 1, column: 1 }]],
    ]);
    const usedKeys: TranslationUsage[] = [
      {
        key: `${DYNAMIC_EXPRESSION_PREFIX}config.labelKey`,
        file: "Component.tsx",
        line: 1,
        column: 1,
        isDynamic: true,
      },
    ];
    const usedKeySet = new Set(usedKeys.map((usage) => usage.key));

    addDynamicKeyReferences(usedKeys, usedKeySet, translations, [], propertyKeyValues);

    expect(usedKeySet.has("chat.roles.assistant")).toBe(true);
    expect(usedKeySet.has("chat.parameters.seedPlaceholder")).toBe(true);
  });

  it("captures JSX attribute translation keys and ignores fieldKey properties", () => {
    const code = `
      const Component = () => <Child labelKey="chat.roles.assistant" fieldKey="" />;
      const config = { fieldKey: "", descriptionKey: "chat.parameters.desc" };
    `;
    const extraction = extractKeysFromContent(code, "Component.tsx");

    expect(extraction.propertyKeyValues.get("labelKey")?.map((usage) => usage.key)).toEqual(["chat.roles.assistant"]);
    expect(extraction.propertyKeyValues.has("fieldKey")).toBe(false);
  });

  it("records labelKey property/JSX usages and literal placeholder text while skipping trivial strings", () => {
    const code = `
      const config = {
        labelKey: "chat.form.configLabel",
        fieldKey: "chat.form.configField",
      };

      const Component = () => (
        <FormInput
          labelKey="chat.form.inputLabel"
          placeholder="Enter your name"
          fieldKey="ignored"
          title="."
          aria-label="id"
        />
      );
    `;

    const extraction = extractKeysFromContent(code, "Component.tsx");
    const labelKeyValues = extraction.propertyKeyValues.get("labelKey")?.map((usage) => usage.key);
    const literalKeys = extraction.usages
      .filter((usage) => usage.key.startsWith("__LITERAL__"))
      .map((usage) => usage.key);

    expect(labelKeyValues).toEqual(["chat.form.configLabel", "chat.form.inputLabel"]);
    expect(extraction.propertyKeyValues.has("fieldKey")).toBe(false);
    expect(literalKeys).toContain("__LITERAL__:Enter your name");
    expect(literalKeys).not.toContain("__LITERAL__:.");
    expect(literalKeys).not.toContain("__LITERAL__:id");
  });

  it("deduplicates missing property keys by file and position", () => {
    const propertyKeyValues = new Map<string, PropertyKeyUsage[]>([
      [
        "labelKey",
        [
          { key: "chat.roles.unknown", file: "Comp.tsx", line: 1, column: 1 },
          { key: "chat.roles.unknown", file: "Comp.tsx", line: 1, column: 1 },
        ],
      ],
    ]);

    const missing = findMissingPropertyKeys(propertyKeyValues, translations);

    expect(missing).toHaveLength(1);
    expect(missing[0].key).toBe("chat.roles.unknown");
  });

  it("treats placeholder property dynamic expressions as valid", () => {
    const result = validateDynamicKey(
      `${DYNAMIC_EXPRESSION_PREFIX}config.placeholder`,
      translations,
      new Map<string, PropertyKeyUsage[]>(),
    );

    expect(result).toBe(false);
  });

  it("flags template literal translation keys as dynamic while keeping reconstructed value", () => {
    const code = `
      function Component(id) {
        return t(\`prefix-\${id}\`);
      }
    `;

    const extraction = extractKeysFromContent(code, "Component.tsx");
    const usage = extraction.usages.find((item) => item.key.includes("prefix-"));

    const expectedKey = "prefix-$" + "{id}";
    expect(usage?.key).toBe(expectedKey);
    expect(usage?.isDynamic).toBe(true);
  });

  it("adds DYNAMIC_EXPRESSION_PREFIX when describing non-literal expressions", () => {
    const code = `
      const config = { titleKey: "chat.title" };
      function Component() {
        return t(config.titleKey);
      }
    `;

    const extraction = extractKeysFromContent(code, "Component.tsx");
    const usage = extraction.usages.find((item) => item.key.startsWith(DYNAMIC_EXPRESSION_PREFIX));

    expect(usage?.key).toBe(`${DYNAMIC_EXPRESSION_PREFIX}config.titleKey`);
    expect(usage?.isDynamic).toBe(true);
  });

  it("records spread and conditional t() arguments as dynamic expressions", () => {
    const code = `
      function Component(keys, enabled) {
        t(...keys.title);
        t(enabled ? "chat.enabled" : "chat.disabled");
      }
    `;

    const extraction = extractKeysFromContent(code, "Component.tsx");
    const dynamicKeys = extraction.usages
      .filter((usage) => usage.key.startsWith(DYNAMIC_EXPRESSION_PREFIX))
      .map((usage) => usage.key);

    expect(dynamicKeys).toContain(`${DYNAMIC_EXPRESSION_PREFIX}keys.title`);
    expect(dynamicKeys).toContain(`${DYNAMIC_EXPRESSION_PREFIX}enabled ? "chat.enabled" : "chat.disabled"`);
  });

  it("uses a placeholder for non-identifier template literal expressions", () => {
    const code = `
      function Component(foo) {
        return t(\`prefix-\${foo.bar}\`);
      }
    `;

    const extraction = extractKeysFromContent(code, "Component.tsx");
    const usage = extraction.usages.find((item) => item.key.startsWith("prefix-"));

    expect(usage?.key).toBe("prefix-$" + "{expression}");
    expect(usage?.isDynamic).toBe(true);
  });

  it("collects static computed property keys and ignores numeric keys", () => {
    const code = `
      const labelKey = "chat.roles.user";
      const config = {
        ["labelKey"]: "chat.roles.assistant",
        1: "chat.roles.user",
        titleKey: "chat.parameters.seedPlaceholder",
      };
    `;

    const extraction = extractKeysFromContent(code, "Component.tsx");

    expect(extraction.propertyKeyValues.get("labelKey")?.map((usage) => usage.key)).toEqual(["chat.roles.assistant"]);
    expect(extraction.propertyKeyValues.get("1")).toBeUndefined();
    expect(extraction.propertyKeyValues.get("titleKey")?.map((usage) => usage.key)).toEqual([
      "chat.parameters.seedPlaceholder",
    ]);
  });

  it("ignores non-i18n JSX attributes and namespaced JSX attributes", () => {
    const code = `
      const Component = () => (
        <FormInput data-label="Save changes" svg:title="Decorative title" />
      );
    `;

    const extraction = extractKeysFromContent(code, "Component.tsx");

    expect(extraction.usages.filter((usage) => usage.key.startsWith("__LITERAL__"))).toEqual([]);
  });

  it.each(["", "1", "***", "href"])("skips trivial JSX i18n literal %p", (value) => {
    const code = `const Component = () => <img alt="${value}" />;`;

    const extraction = extractKeysFromContent(code, "Component.tsx");

    expect(extraction.usages.filter((usage) => usage.key.startsWith("__LITERAL__"))).toEqual([]);
  });

  it("still detects literal labels in test files (caller must filter __LITERAL__ from test files)", () => {
    const code = `
      const Component = () => <Child label="Add rule" />;
    `;

    const extraction = extractKeysFromContent(code, "Component.test.tsx");
    const literalKeys = extraction.usages
      .filter((usage) => usage.key.startsWith("__LITERAL__"))
      .map((usage) => usage.key);

    // extractKeysFromContent itself is unaware of test files; the caller (check-i18n-keys.ts) filters these out
    expect(literalKeys).toContain("__LITERAL__:Add rule");
  });

  it('detects tRef.current("key") as a translation usage', () => {
    const code = `
      function Component() {
        const tRef = useRef(t);
        notify({ message: tRef.current("userSettings.messages.settingResetWarning") });
      }
    `;

    const extraction = extractKeysFromContent(code, "Component.tsx");

    expect(extraction.usages).toContainEqual(
      expect.objectContaining({ key: "userSettings.messages.settingResetWarning" }),
    );
  });

  it("ignores current() calls on refs that are not named tRef", () => {
    const code = `
      function Component() {
        const handleErrorRef = useRef(handleError);
        handleErrorRef.current("chat.sessions.titleGenerateError");
      }
    `;

    const extraction = extractKeysFromContent(code, "Component.tsx");

    expect(extraction.usages).toEqual([]);
  });

  it("ignores class token properties whose names end with Key", () => {
    const code = `
      export const SURFACE_LAYOUT = {
        settingsField: {
          formKey: "text-sm font-semibold leading-6 text-foreground",
          titleKey: "chat.parameters.seedPlaceholder",
        },
      };
    `;

    const extraction = extractKeysFromContent(code, "frontend/src/components/layout/layout-tokens.ts");

    expect(extraction.propertyKeyValues.has("formKey")).toBe(false);
    expect(extraction.propertyKeyValues.get("titleKey")?.map((usage) => usage.key)).toEqual([
      "chat.parameters.seedPlaceholder",
    ]);
  });

  it("falls back to regex extraction when AST parsing fails", () => {
    const parseSpy = vi.spyOn(tsEstree, "parse").mockImplementation(() => {
      throw new Error("forced parse error");
    });
    const warnSpy = vi.spyOn(console, "warn").mockImplementation(() => {});
    const code = `function Broken() { return t("chat.roles.user"); }`;

    const extraction = extractKeysFromContent(code, "Broken.tsx");

    expect(extraction.usages).toEqual([
      expect.objectContaining({
        key: "chat.roles.user",
        file: "Broken.tsx",
        line: 1,
      }),
    ]);
    expect(extraction.propertyKeyValues.size).toBe(0);
    expect(parseSpy).toHaveBeenCalled();

    parseSpy.mockRestore();
    warnSpy.mockRestore();
  });
});

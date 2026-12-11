import fs from "node:fs/promises";
import os from "node:os";
import path from "node:path";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { DYNAMIC_EXPRESSION_PREFIX, type PropertyKeyUsage, type TranslationUsage } from "./ast-parser.js";
import {
  addDynamicKeyReferences,
  extractErrorCodesFromPython,
  extractErrorCodesFromTypeScript,
  findMissingInterpolationVariables,
  findMissingPropertyKeys,
  findUnusedKeys,
  keyExists,
  validateDynamicKey,
} from "./key-validator.js";

const translations = {
  chat: {
    roles: {
      user: "User",
      assistant: "Assistant",
    },
    shortcuts: {
      optionA: "A",
      optionB: "B",
    },
  },
  models: {
    releaseAllDescription: "Release {{model}} from every tab",
    count: "{{count}} models",
  },
  apiKeys: {
    create: {
      form: {
        scopeOptions: {
          read: "Read",
        },
      },
    },
  },
};

describe("key-validator helpers", () => {
  it("finds missing interpolation variables from the locale source of truth", () => {
    const missing = findMissingInterpolationVariables(
      [
        {
          key: "models.releaseAllDescription",
          file: "Component.tsx",
          line: 10,
          column: 12,
          interpolation: { providedKeys: [], isStatic: true },
        },
        {
          key: "models.count",
          file: "Component.tsx",
          line: 11,
          column: 12,
          interpolation: { providedKeys: ["count"], isStatic: true },
        },
      ],
      translations,
    );

    expect(missing).toEqual([
      {
        key: "models.releaseAllDescription",
        variable: "model",
        file: "Component.tsx",
        line: 10,
        column: 12,
      },
    ]);
  });

  it("skips calls whose interpolation options cannot be resolved statically", () => {
    const missing = findMissingInterpolationVariables(
      [
        {
          key: "models.releaseAllDescription",
          file: "Component.tsx",
          line: 10,
          column: 12,
          interpolation: { providedKeys: [], isStatic: false },
        },
      ],
      translations,
    );

    expect(missing).toEqual([]);
  });

  it("checks existence of nested keys", () => {
    expect(keyExists("chat.roles.user", translations)).toBe(true);
    expect(keyExists("chat.roles.admin", translations)).toBe(false);
  });

  it("validates dynamic template keys by pattern", () => {
    const pattern = "apiKeys.create.form.scopeOptions." + "$" + "{scopeId}";
    const result = validateDynamicKey(pattern, translations);
    expect(result).toBe(false);
  });

  it("treats dynamic expressions with property candidates as valid", () => {
    const propertyKeyValues = new Map<string, PropertyKeyUsage[]>([
      ["labelKey", [{ key: "chat.roles.user", file: "Comp.tsx", line: 1, column: 1 }]],
    ]);
    const result = validateDynamicKey(`${DYNAMIC_EXPRESSION_PREFIX}config.labelKey`, translations, propertyKeyValues);
    expect(result).toBe(false);
  });

  it("marks dynamic expressions without candidates as missing", () => {
    const result = validateDynamicKey(`${DYNAMIC_EXPRESSION_PREFIX}config.labelKey`, translations);
    expect(result).toBe(true);
  });

  it("adds dynamic pattern keys and property keys to used set", () => {
    const usedKeys: TranslationUsage[] = [
      {
        key: "chat.roles.user",
        file: "Comp.tsx",
        line: 1,
        column: 1,
      },
      {
        key: "apiKeys.create.form.scopeOptions." + "$" + "{scope}",
        file: "Comp.tsx",
        line: 2,
        column: 1,
        isDynamic: true,
      },
    ];
    const propertyKeyValues = new Map<string, PropertyKeyUsage[]>([
      ["labelKey", [{ key: "chat.roles.assistant", file: "Comp.tsx", line: 1, column: 1 }]],
    ]);
    const usedKeySet = new Set<string>(usedKeys.map((usage) => usage.key));

    addDynamicKeyReferences(usedKeys, usedKeySet, translations, ["chat.shortcuts."], propertyKeyValues);

    expect(usedKeySet.has("chat.roles.user")).toBe(true);
    expect(usedKeySet.has("chat.shortcuts.optionA")).toBe(true);
    expect(usedKeySet.has("chat.shortcuts.optionB")).toBe(true);
    expect(usedKeySet.has("chat.roles.assistant")).toBe(true);
  });

  it("finds missing property keys with locations", () => {
    const propertyKeyValues = new Map<string, PropertyKeyUsage[]>([
      ["labelKey", [{ key: "chat.roles.manager", file: "Comp.tsx", line: 10, column: 5 }]],
    ]);
    const missing = findMissingPropertyKeys(propertyKeyValues, translations);

    expect(missing).toEqual([{ key: "chat.roles.manager", file: "Comp.tsx", line: 10, column: 5 }]);
  });

  it("deduplicates missing property keys at same location", () => {
    const dup = { key: "chat.roles.unknown", file: "A.tsx", line: 1, column: 1 };
    const propertyKeyValues = new Map<string, PropertyKeyUsage[]>([["k1", [dup, dup]]]);
    const missing = findMissingPropertyKeys(propertyKeyValues, translations);
    expect(missing).toHaveLength(1);
  });

  it("skips existing property keys", () => {
    const propertyKeyValues = new Map<string, PropertyKeyUsage[]>([
      ["k1", [{ key: "chat.roles.user", file: "A.tsx", line: 1, column: 1 }]],
    ]);
    const missing = findMissingPropertyKeys(propertyKeyValues, translations);
    expect(missing).toHaveLength(0);
  });

  it("validateDynamicKey: error_code property expression is not missing", () => {
    const result = validateDynamicKey(`${DYNAMIC_EXPRESSION_PREFIX}err.error_code`, translations);
    expect(result).toBe(false);
  });

  it("validateDynamicKey: placeholder property expression is not missing", () => {
    const result = validateDynamicKey(`${DYNAMIC_EXPRESSION_PREFIX}field.placeholder`, translations);
    expect(result).toBe(false);
  });

  it("validateDynamicKey: generic code property expression is missing", () => {
    const result = validateDynamicKey(`${DYNAMIC_EXPRESSION_PREFIX}option.code`, translations);
    expect(result).toBe(true);
  });

  it("validateDynamicKey: clientErrorCode identifier expression is not missing", () => {
    const result = validateDynamicKey(`${DYNAMIC_EXPRESSION_PREFIX}clientErrorCode`, translations);
    expect(result).toBe(false);
  });

  it("validateDynamicKey: static missing key is missing", () => {
    const result = validateDynamicKey("chat.nonexistent", translations);
    expect(result).toBe(true);
  });

  it("validateDynamicKey: static existing key is not missing", () => {
    const result = validateDynamicKey("chat.roles.user", translations);
    expect(result).toBe(false);
  });

  it("addDynamicKeyReferences: no-op when no dynamic usages and no patterns", () => {
    const usedKeys: TranslationUsage[] = [{ key: "chat.roles.user", file: "A.tsx", line: 1, column: 1 }];
    const usedKeySet = new Set<string>(["chat.roles.user"]);
    addDynamicKeyReferences(usedKeys, usedKeySet, translations, [], undefined);
    expect(usedKeySet.size).toBe(1);
  });
});

describe("findUnusedKeys", () => {
  const trans = {
    chat: { roles: { user: "User", admin: "Admin" } },
    error: { notFound: "Not found" },
  };

  it("returns empty when all keys are used", () => {
    const usedKeys = new Set(["chat.roles.user", "chat.roles.admin", "error.notFound"]);
    const errorCodes = new Set<string>();
    const { unusedKeys, excludedErrorKeys } = findUnusedKeys(trans, usedKeys, errorCodes);
    expect(unusedKeys).toHaveLength(0);
    expect(excludedErrorKeys).toBe(0);
  });

  it("returns unused leaf keys", () => {
    const usedKeys = new Set(["chat.roles.user"]);
    const { unusedKeys } = findUnusedKeys(trans, usedKeys, new Set());
    expect(unusedKeys).toContain("chat.roles.admin");
    expect(unusedKeys).toContain("error.notFound");
    expect(unusedKeys).not.toContain("chat.roles.user");
  });

  it("excludes error code keys from unusedKeys and counts them", () => {
    const usedKeys = new Set(["chat.roles.user", "chat.roles.admin"]);
    const errorCodes = new Set(["error.notFound"]);
    const { unusedKeys, excludedErrorKeys } = findUnusedKeys(trans, usedKeys, errorCodes);
    expect(unusedKeys).not.toContain("error.notFound");
    expect(excludedErrorKeys).toBe(1);
  });

  it("does not traverse into nested objects as leaf keys", () => {
    const { unusedKeys } = findUnusedKeys(trans, new Set(), new Set());
    // nested objects are not themselves keys; only leaf values are
    expect(unusedKeys).not.toContain("chat");
    expect(unusedKeys).not.toContain("chat.roles");
  });
});

describe("extractErrorCodesFromPython", () => {
  let tempDir: string;

  beforeEach(async () => {
    tempDir = await fs.mkdtemp(path.join(os.tmpdir(), "i18n-errcode-"));
  });

  afterEach(async () => {
    await fs.rm(tempDir, { recursive: true, force: true });
  });

  it("extracts error codes matching pattern", async () => {
    const file = path.join(tempDir, "codes.py");
    await fs.writeFile(file, `NOT_FOUND = "error.not_found"\nBAD_REQ = "error.bad_request"\n`);
    const codes = await extractErrorCodesFromPython(file);
    expect(codes.has("error.not_found")).toBe(true);
    expect(codes.has("error.bad_request")).toBe(true);
  });

  it("ignores lines not matching the pattern", async () => {
    const file = path.join(tempDir, "codes.py");
    await fs.writeFile(file, `FOO = "not_an_error_code"\nBAR = "error.valid"\n`);
    const codes = await extractErrorCodesFromPython(file);
    expect(codes.has("not_an_error_code")).toBe(false);
    expect(codes.has("error.valid")).toBe(true);
  });

  it("returns empty set when file does not exist", async () => {
    const warnSpy = vi.spyOn(console, "warn").mockImplementation(() => {});
    const codes = await extractErrorCodesFromPython(path.join(tempDir, "nonexistent.py"));
    warnSpy.mockRestore();
    expect(codes.size).toBe(0);
  });

  it("returns empty set for file with no error codes", async () => {
    const file = path.join(tempDir, "empty.py");
    await fs.writeFile(file, `x = 1\ny = "hello"\n`);
    const codes = await extractErrorCodesFromPython(file);
    expect(codes.size).toBe(0);
  });
});

describe("extractErrorCodesFromTypeScript", () => {
  let tempDir: string;

  beforeEach(async () => {
    tempDir = await fs.mkdtemp(path.join(os.tmpdir(), "i18n-ts-errcode-"));
  });

  afterEach(async () => {
    await fs.rm(tempDir, { recursive: true, force: true });
  });

  it("extracts client error codes matching pattern", async () => {
    const file = path.join(tempDir, "errors.ts");
    await fs.writeFile(
      file,
      `export const CLIENT_ERROR_CODE = {\n  FOO: "error.client.foo",\n  BAR: "error.client.bar",\n} as const;\n`,
    );
    const codes = await extractErrorCodesFromTypeScript(file);
    expect(codes.has("error.client.foo")).toBe(true);
    expect(codes.has("error.client.bar")).toBe(true);
  });

  it("ignores lines not matching the pattern", async () => {
    const file = path.join(tempDir, "errors.ts");
    await fs.writeFile(file, `export const NOT_AN_ERROR_CODE = "not_an_error_code";\nFOO: "error.valid",\n`);
    const codes = await extractErrorCodesFromTypeScript(file);
    expect(codes.has("not_an_error_code")).toBe(false);
    expect(codes.has("error.valid")).toBe(true);
  });

  it("returns empty set when file does not exist", async () => {
    const warnSpy = vi.spyOn(console, "warn").mockImplementation(() => {});
    const codes = await extractErrorCodesFromTypeScript(path.join(tempDir, "nonexistent.ts"));
    warnSpy.mockRestore();
    expect(codes.size).toBe(0);
  });
});

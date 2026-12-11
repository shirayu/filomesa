import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { runCheck } from "./check-forbidden-usage-frontend";

describe("check-forbidden-usage-frontend", () => {
  let testDir: string;
  let frontendSrcDir: string;

  beforeEach(() => {
    testDir = fs.mkdtempSync(path.join(os.tmpdir(), "test-forbidden-usage-"));
    frontendSrcDir = path.join(testDir, "frontend", "src");
    fs.mkdirSync(frontendSrcDir, { recursive: true });
  });

  afterEach(() => {
    fs.rmSync(testDir, { recursive: true, force: true });
  });

  it("should detect direct localStorage.setItem usage", () => {
    const testFile = path.join(frontendSrcDir, "test.ts");
    fs.writeFileSync(
      testFile,
      `
export function saveData(key: string, value: string) {
  localStorage.setItem(key, value);
}
    `,
    );

    const issues = runCheck(testDir);

    expect(issues).toHaveLength(1);
    expect(issues[0].message).toContain("Direct localStorage access is forbidden");
    expect(issues[0].message).toContain("unified storage API");
  });

  it("should detect direct localStorage.getItem usage", () => {
    const testFile = path.join(frontendSrcDir, "test.tsx");
    fs.writeFileSync(
      testFile,
      `
export function loadData(key: string) {
  return localStorage.getItem(key);
}
    `,
    );

    const issues = runCheck(testDir);

    expect(issues).toHaveLength(1);
    expect(issues[0].file).toContain("test.tsx");
  });

  it("should detect direct localStorage.removeItem usage", () => {
    const testFile = path.join(frontendSrcDir, "component.tsx");
    fs.writeFileSync(
      testFile,
      `
export function clearData(key: string) {
  localStorage.removeItem(key);
}
    `,
    );

    const issues = runCheck(testDir);

    expect(issues).toHaveLength(1);
  });

  it("should detect direct localStorage.clear usage", () => {
    const testFile = path.join(frontendSrcDir, "utils.ts");
    fs.writeFileSync(
      testFile,
      `
export function clearAll() {
  localStorage.clear();
}
    `,
    );

    const issues = runCheck(testDir);

    expect(issues).toHaveLength(1);
  });

  it("should allow localStorage in storage.ts implementation", () => {
    const storageFile = path.join(frontendSrcDir, "services", "storage.ts");
    fs.mkdirSync(path.dirname(storageFile), { recursive: true });
    fs.writeFileSync(
      storageFile,
      `
export function setStorageValue(key: string, value: string) {
  localStorage.setItem(key, value);
}
    `,
    );

    const issues = runCheck(testDir);

    expect(issues).toHaveLength(0);
  });

  it("should allow localStorage in useLocalStorage.ts implementation", () => {
    const hookFile = path.join(frontendSrcDir, "hooks", "useLocalStorage.ts");
    fs.mkdirSync(path.dirname(hookFile), { recursive: true });
    fs.writeFileSync(
      hookFile,
      `
export function useLocalStorage() {
  return localStorage.getItem("key");
}
    `,
    );

    const issues = runCheck(testDir);

    expect(issues).toHaveLength(0);
  });

  it("should detect multiple violations in one file", () => {
    const testFile = path.join(frontendSrcDir, "multi.ts");
    fs.writeFileSync(
      testFile,
      `
export function saveAndLoad(key: string, value: string) {
  localStorage.setItem(key, value);
  const data = localStorage.getItem(key);
  return data;
}

export function clearData(key: string) {
  localStorage.removeItem(key);
}
    `,
    );

    const issues = runCheck(testDir);

    expect(issues).toHaveLength(3);
  });

  it("should not detect false positives", () => {
    const testFile = path.join(frontendSrcDir, "safe.ts");
    fs.writeFileSync(
      testFile,
      `
import { getStorageValue, setStorageValue } from "@/services/storage";
import { STORAGE_KEYS } from "@/constants/cache";

export function saveData(value: string) {
  setStorageValue({ key: STORAGE_KEYS.MY_KEY }, value);
}

export function loadData() {
  return getStorageValue({ key: STORAGE_KEYS.MY_KEY });
}
    `,
    );

    const issues = runCheck(testDir);

    expect(issues).toHaveLength(0);
  });

  it("should detect string literal keys passed to useLocalStorage", () => {
    const testFile = path.join(frontendSrcDir, "component.tsx");
    fs.writeFileSync(
      testFile,
      `
import { useLocalStorage } from "@/hooks/useLocalStorage";

export function Component() {
  return useLocalStorage({ key: "chat.pinMarkedModelsFirst", defaultValue: false });
}
    `,
    );

    const issues = runCheck(testDir);

    expect(issues).toHaveLength(1);
    expect(issues[0].message).toContain("Storage keys must come from STORAGE_KEYS");
  });

  it("should detect string literal keys passed to removeStorageValue", () => {
    const testFile = path.join(frontendSrcDir, "utils.ts");
    fs.writeFileSync(
      testFile,
      `
import { removeStorageValue } from "@/services/storage";

export function clearData() {
  removeStorageValue("access_token");
}
    `,
    );

    const issues = runCheck(testDir);

    expect(issues).toHaveLength(1);
    expect(issues[0].message).toContain("Storage keys must come from STORAGE_KEYS");
  });

  it("should detect direct clipboard APIs in regular frontend files", () => {
    const testFile = path.join(frontendSrcDir, "component.ts");
    fs.writeFileSync(
      testFile,
      `
export async function copy(value: string) {
  await navigator.clipboard?.writeText(value);
  document.execCommand("copy");
}
    `,
    );

    const issues = runCheck(testDir);

    expect(issues).toHaveLength(2);
    expect(issues.map(({ message }) => message)).toEqual([
      expect.stringContaining("navigator.clipboard.writeText"),
      expect.stringContaining('document.execCommand("copy")'),
    ]);
  });

  it("should allow execCommand calls that do not copy to the clipboard", () => {
    const testFile = path.join(frontendSrcDir, "component.ts");
    fs.writeFileSync(testFile, 'document.execCommand("selectAll");');

    expect(runCheck(testDir)).toHaveLength(0);
  });

  it("should allow clipboard APIs only in the shared utility and its tests", () => {
    for (const fileName of ["utils/clipboard.ts", "utils/clipboard.test.ts"]) {
      const allowedFile = path.join(frontendSrcDir, fileName);
      fs.mkdirSync(path.dirname(allowedFile), { recursive: true });
      fs.writeFileSync(
        allowedFile,
        `
export async function copy(value: string) {
  await navigator.clipboard?.writeText(value);
  document.execCommand("copy");
}
      `,
      );
    }

    expect(runCheck(testDir)).toHaveLength(0);
  });

  it("should still detect clipboard APIs in a storage-allowed file", () => {
    const storageFile = path.join(frontendSrcDir, "services", "storage.ts");
    fs.mkdirSync(path.dirname(storageFile), { recursive: true });
    fs.writeFileSync(storageFile, 'navigator.clipboard?.writeText("value");');

    const issues = runCheck(testDir);

    expect(issues).toHaveLength(1);
    expect(issues[0].message).toContain("navigator.clipboard.writeText");
  });

  it("should still detect storage APIs and raw keys in a clipboard-allowed file", () => {
    const clipboardFile = path.join(frontendSrcDir, "utils", "clipboard.ts");
    fs.mkdirSync(path.dirname(clipboardFile), { recursive: true });
    fs.writeFileSync(
      clipboardFile,
      `
localStorage.getItem("key");
removeStorageValue("raw-key");
      `,
    );

    const issues = runCheck(testDir);

    expect(issues).toHaveLength(2);
    expect(issues.some(({ message }) => message.includes("Direct localStorage access"))).toBe(true);
    expect(issues.some(({ message }) => message.includes("Storage keys must come from STORAGE_KEYS"))).toBe(true);
  });
});

import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { afterEach, describe, expect, it } from "vitest";
import { runCheck } from "./check-cross-tab-singleton-export";

const temporaryDirectories: string[] = [];

const createProject = (files: Record<string, string>) => {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), "cross-tab-singleton-export-"));
  for (const [relativePath, source] of Object.entries(files)) {
    const filePath = path.join(root, relativePath);
    fs.mkdirSync(path.dirname(filePath), { recursive: true });
    fs.writeFileSync(filePath, source, "utf8");
  }
  temporaryDirectories.push(root);
  return root;
};

describe("check-cross-tab-singleton-export", () => {
  afterEach(() => {
    for (const directory of temporaryDirectories) fs.rmSync(directory, { recursive: true, force: true });
    temporaryDirectories.length = 0;
  });

  it("flags a plain module-level singleton export in crossTabEvents.ts", () => {
    const root = createProject({
      "frontend/src/services/crossTabEvents.ts": `
export const createCrossTabEventService = () => ({ close() {} });
export const crossTabEventService = createCrossTabEventService();
`,
    });
    expect(runCheck(root)).toHaveLength(1);
  });

  it("flags reintroduction under a different export name", () => {
    const root = createProject({
      "frontend/src/services/crossTabEvents.ts": `
export const createCrossTabEventService = () => ({ close() {} });
export const sharedCrossTabEventInstance = createCrossTabEventService();
`,
    });
    expect(runCheck(root)).toHaveLength(1);
  });

  it("flags reintroduction even with a singleton-effect-exempt comment", () => {
    const root = createProject({
      "frontend/src/services/crossTabEvents.ts": `
export const createCrossTabEventService = () => ({ close() {} });

// lint: singleton-effect-exempt - AuthProvider and feature lifecycle owners own subscriptions to this shared cross-tab runtime hint service
export const crossTabEventService = createCrossTabEventService();
`,
    });
    expect(runCheck(root)).toHaveLength(1);
  });

  it("flags an unexported module-level call in a different, unrelated file", () => {
    const root = createProject({
      "frontend/src/services/crossTabEvents.ts": `
export const createCrossTabEventService = () => ({ close() {} });
`,
      "frontend/src/features/chat/sessions/leakyModuleSingleton.ts": `
import { createCrossTabEventService } from "@/services/crossTabEvents";
const service = createCrossTabEventService();
export const getService = () => service;
`,
    });
    expect(runCheck(root)).toHaveLength(1);
  });

  it("allows the factory export without a module-level instance", () => {
    const root = createProject({
      "frontend/src/services/crossTabEvents.ts": `
export const createCrossTabEventService = () => {
  window.addEventListener("storage", () => {});
  return { close() {} };
};
`,
    });
    expect(runCheck(root)).toHaveLength(0);
  });

  it("allows calling the factory inside a function body in an arbitrary file", () => {
    const root = createProject({
      "frontend/src/services/crossTabEvents.ts": `
export const createCrossTabEventService = () => ({ close() {} });
`,
      "frontend/src/hooks/useCrossTabEventServiceLocally.ts": `
import { createCrossTabEventService } from "@/services/crossTabEvents";
export const useCrossTabEventServiceLocally = () => {
  const service = createCrossTabEventService();
  return service;
};
`,
    });
    expect(runCheck(root)).toHaveLength(0);
  });

  it("allows the module-level call inside CrossTabEventProvider.tsx", () => {
    const root = createProject({
      "frontend/src/services/crossTabEvents.ts": `
export const createCrossTabEventService = () => ({ close() {} });
`,
      "frontend/src/services/CrossTabEventProvider.tsx": `
import { createCrossTabEventService } from "./crossTabEvents";
const service = createCrossTabEventService();
export const CrossTabEventProvider = () => null;
`,
    });
    expect(runCheck(root)).toHaveLength(0);
  });

  it("allows module-level calls in test files", () => {
    const root = createProject({
      "frontend/src/services/crossTabEvents.ts": `
export const createCrossTabEventService = () => ({ close() {} });
`,
      "frontend/src/services/crossTabEvents.integration.test.ts": `
import { createCrossTabEventService } from "./crossTabEvents";
const serviceA = createCrossTabEventService();
`,
    });
    expect(runCheck(root)).toHaveLength(0);
  });

  it("returns no issues when frontend/src does not exist", () => {
    const root = fs.mkdtempSync(path.join(os.tmpdir(), "cross-tab-singleton-export-"));
    temporaryDirectories.push(root);
    expect(runCheck(root)).toHaveLength(0);
  });
});

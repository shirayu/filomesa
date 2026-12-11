import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { afterEach, describe, expect, it } from "vitest";
import { runCheck } from "./check-cross-tab-event-provider-composition";

const temporaryDirectories: string[] = [];

const createProject = (files: Record<string, string>) => {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), "cross-tab-provider-composition-"));
  const projectFiles = {
    "frontend/src/services/CrossTabEventProvider.tsx": `
export const CrossTabEventProvider = ({ children }: { children: unknown }) => children;
`,
    ...files,
  };
  for (const [relativePath, source] of Object.entries(projectFiles)) {
    const filePath = path.join(root, relativePath);
    fs.mkdirSync(path.dirname(filePath), { recursive: true });
    fs.writeFileSync(filePath, source, "utf8");
  }
  temporaryDirectories.push(root);
  return root;
};

describe("check-cross-tab-event-provider-composition", () => {
  afterEach(() => {
    for (const directory of temporaryDirectories) fs.rmSync(directory, { recursive: true, force: true });
    temporaryDirectories.length = 0;
  });

  it("allows exactly one Provider element in App", () => {
    const root = createProject({
      "frontend/src/App.tsx": `
import { CrossTabEventProvider } from "@/services/CrossTabEventProvider";
export const App = () => <CrossTabEventProvider><main /></CrossTabEventProvider>;
`,
    });

    expect(runCheck(root)).toEqual([]);
  });

  it("tracks an aliased Provider import in App", () => {
    const root = createProject({
      "frontend/src/App.tsx": `
import { CrossTabEventProvider as AppCrossTabOwner } from "./services/CrossTabEventProvider";
export const App = () => <AppCrossTabOwner><main /></AppCrossTabOwner>;
`,
    });

    expect(runCheck(root)).toEqual([]);
  });

  it("tracks a namespace Provider import in App", () => {
    const root = createProject({
      "frontend/src/App.tsx": `
import * as CrossTabRuntime from "@/services/CrossTabEventProvider";
export const App = () => <CrossTabRuntime.CrossTabEventProvider><main /></CrossTabRuntime.CrossTabEventProvider>;
`,
    });

    expect(runCheck(root)).toEqual([]);
  });

  it("flags a missing Provider in App", () => {
    const root = createProject({
      "frontend/src/App.tsx": `
export const App = () => <main />;
`,
    });

    expect(runCheck(root).map((issue) => issue.message)).toEqual([
      "App.tsx must import CrossTabEventProvider exactly once from the canonical Provider module.",
      "App.tsx must render exactly one CrossTabEventProvider; found 0.",
    ]);
  });

  it("flags two Provider elements in App", () => {
    const root = createProject({
      "frontend/src/App.tsx": `
import { CrossTabEventProvider } from "@/services/CrossTabEventProvider";
export const App = () => (
  <CrossTabEventProvider>
    <CrossTabEventProvider><main /></CrossTabEventProvider>
  </CrossTabEventProvider>
);
`,
    });

    expect(runCheck(root).map((issue) => issue.message)).toEqual([
      "App.tsx must render exactly one CrossTabEventProvider; found 2.",
    ]);
  });

  it("flags an aliased relative Provider import outside App", () => {
    const root = createProject({
      "frontend/src/App.tsx": `
import { CrossTabEventProvider } from "@/services/CrossTabEventProvider";
export const App = () => <CrossTabEventProvider><main /></CrossTabEventProvider>;
`,
      "frontend/src/pages/chat.tsx": `
import { CrossTabEventProvider as NestedProvider } from "../services/CrossTabEventProvider";
export const ChatPage = () => <NestedProvider><main /></NestedProvider>;
`,
    });

    const issues = runCheck(root);
    expect(issues).toHaveLength(1);
    expect(issues[0]?.file).toBe("frontend/src/pages/chat.tsx");
    expect(issues[0]?.message).toContain("Only frontend/src/App.tsx may import");
  });

  it("flags a namespace Provider import outside App", () => {
    const root = createProject({
      "frontend/src/App.tsx": `
import { CrossTabEventProvider } from "@/services/CrossTabEventProvider";
export const App = () => <CrossTabEventProvider><main /></CrossTabEventProvider>;
`,
      "frontend/src/pages/chat.tsx": `
import * as CrossTabRuntime from "@/services/CrossTabEventProvider";
export const ChatPage = () => <CrossTabRuntime.CrossTabEventProvider><main /></CrossTabRuntime.CrossTabEventProvider>;
`,
    });

    const issues = runCheck(root);
    expect(issues).toHaveLength(1);
    expect(issues[0]?.file).toBe("frontend/src/pages/chat.tsx");
  });

  it("flags a Provider re-export outside App", () => {
    const root = createProject({
      "frontend/src/App.tsx": `
import { CrossTabEventProvider } from "@/services/CrossTabEventProvider";
export const App = () => <CrossTabEventProvider><main /></CrossTabEventProvider>;
`,
      "frontend/src/services/index.ts": `
export { CrossTabEventProvider } from "./CrossTabEventProvider";
`,
    });

    const issues = runCheck(root);
    expect(issues).toHaveLength(1);
    expect(issues[0]?.file).toBe("frontend/src/services/index.ts");
    expect(issues[0]?.message).toContain("re-export");
  });

  it("flags a dynamic import of the Provider module outside App", () => {
    const root = createProject({
      "frontend/src/App.tsx": `
import { CrossTabEventProvider } from "@/services/CrossTabEventProvider";
export const App = () => <CrossTabEventProvider><main /></CrossTabEventProvider>;
`,
      "frontend/src/pages/chat.tsx": `
export const loadNestedProvider = () => import("@/services/CrossTabEventProvider");
`,
    });

    const issues = runCheck(root);
    expect(issues).toHaveLength(1);
    expect(issues[0]?.file).toBe("frontend/src/pages/chat.tsx");
    expect(issues[0]?.message).toContain("dynamically import");
  });

  it("ignores Provider imports in tests", () => {
    const root = createProject({
      "frontend/src/App.tsx": `
import { CrossTabEventProvider } from "@/services/CrossTabEventProvider";
export const App = () => <CrossTabEventProvider><main /></CrossTabEventProvider>;
`,
      "frontend/src/pages/chat.test.tsx": `
import { CrossTabEventProvider } from "@/services/CrossTabEventProvider";
export const TestTree = () => <CrossTabEventProvider><main /></CrossTabEventProvider>;
`,
    });

    expect(runCheck(root)).toEqual([]);
  });

  it("ignores an unrelated local component with the same name", () => {
    const root = createProject({
      "frontend/src/App.tsx": `
import { CrossTabEventProvider } from "@/services/CrossTabEventProvider";
export const App = () => <CrossTabEventProvider><main /></CrossTabEventProvider>;
`,
      "frontend/src/pages/chat.tsx": `
const CrossTabEventProvider = ({ children }: { children: unknown }) => children;
export const ChatPage = () => <CrossTabEventProvider><main /></CrossTabEventProvider>;
`,
    });

    expect(runCheck(root)).toEqual([]);
  });

  it("returns no issues when frontend/src does not exist", () => {
    const root = fs.mkdtempSync(path.join(os.tmpdir(), "cross-tab-provider-composition-"));
    temporaryDirectories.push(root);

    expect(runCheck(root)).toEqual([]);
  });
});

import fs from "node:fs/promises";
import os from "node:os";
import path from "node:path";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { FrontendArchitectureChecker } from "./checker.js";
import { LayerType } from "./types.js";

let tempDir: string;

async function writeSourceFile(frontendRoot: string, relativePath: string, content: string): Promise<void> {
  const fullPath = path.join(frontendRoot, "src", relativePath);
  await fs.mkdir(path.dirname(fullPath), { recursive: true });
  await fs.writeFile(fullPath, content);
}

describe("FrontendArchitectureChecker", () => {
  beforeEach(async () => {
    tempDir = await fs.mkdtemp(path.join(os.tmpdir(), "frontend-arch-"));
  });

  afterEach(async () => {
    await fs.rm(tempDir, { recursive: true, force: true });
  });

  it("collects statistics and reports feature dependency violations", async () => {
    const frontendRoot = path.join(tempDir, "frontend");

    await writeSourceFile(
      frontendRoot,
      "features/alpha/components/A.ts",
      `import "@/features/beta/utils/helper";
import "@/hooks/useGlobal";
import "@/pages/Home";
import "react";

export const Component = () => null;
`,
    );

    await writeSourceFile(
      frontendRoot,
      "hooks/useGlobal.ts",
      `import "@/features/alpha/components/A";
export const useGlobal = () => null;
`,
    );

    await writeSourceFile(frontendRoot, "features/beta/utils/helper.ts", `export const helper = () => "ok";`);
    await writeSourceFile(frontendRoot, "pages/Home.ts", "export const Home = () => null;");

    const checker = new FrontendArchitectureChecker(frontendRoot);
    await checker.checkAllFiles();

    expect(checker.hasViolations).toBe(true);

    const violations = checker.getViolations();
    expect(violations).toHaveLength(3);
    expect(violations).toEqual(
      expect.arrayContaining([
        expect.objectContaining({
          violationType: "features/alpha \u2192 features/beta",
          filePath: path.join("frontend", "src", "features", "alpha", "components", "A.ts"),
        }),
        expect.objectContaining({
          violationType: "features/alpha \u2192 pages",
          filePath: path.join("frontend", "src", "features", "alpha", "components", "A.ts"),
        }),
        expect.objectContaining({
          violationType: "hooks \u2192 feature",
          filePath: path.join("frontend", "src", "hooks", "useGlobal.ts"),
        }),
      ]),
    );

    const alphaStats = checker.getFeatureStats().get("alpha");
    expect(alphaStats).toBeDefined();
    expect(alphaStats?.violations).toBe(2);
    expect(alphaStats?.dependencies.feature).toBe(1);
    expect(alphaStats?.dependencies.pages).toBe(1);
    expect(alphaStats?.dependencies.hooks).toBe(1);
    expect(alphaStats?.dependencies.external).toBe(1);

    const hookStats = checker.getLayerStats().get(LayerType.HOOKS);
    expect(hookStats?.files).toBe(1);
    expect(hookStats?.dependencies.feature).toBe(1);
  });

  it("flags shared exports when fewer than two subfeatures use them internally", async () => {
    const frontendRoot = path.join(tempDir, "frontend");

    await writeSourceFile(frontendRoot, "features/chat/shared/utils.ts", `export const sharedUtil = () => "ok";`);

    await writeSourceFile(
      frontendRoot,
      "features/chat/alpha/components/A.ts",
      `import { sharedUtil } from "@/features/chat/shared/utils";
export const Component = () => null;
`,
    );

    const checker = new FrontendArchitectureChecker(frontendRoot);
    await checker.checkAllFiles();

    expect(checker.hasViolations).toBe(true);

    const violations = checker.getViolations();
    expect(violations).toHaveLength(1);
    expect(violations[0]).toEqual(
      expect.objectContaining({
        violationType: "shared export usage (requires internal >= 2)",
        filePath: "__shared_usage__",
      }),
    );
  });

  it("flags page-level hook exports under pages/ regardless of filename", async () => {
    const frontendRoot = path.join(tempDir, "frontend");

    await writeSourceFile(frontendRoot, "pages/reports/state.ts", "export const useReportsPageState = () => null;");

    const checker = new FrontendArchitectureChecker(frontendRoot);
    await checker.checkAllFiles();

    expect(checker.hasViolations).toBe(true);
    expect(checker.getViolations()).toEqual(
      expect.arrayContaining([
        expect.objectContaining({
          violationType: "pages logic file placement",
          importStatement: "(file placement)",
          filePath: path.join("frontend", "src", "pages", "reports", "state.ts"),
        }),
      ]),
    );
  });

  it("also flags barrel re-export files under pages/chat/", async () => {
    const frontendRoot = path.join(tempDir, "frontend");

    await writeSourceFile(
      frontendRoot,
      "pages/chat/chatPage.ts",
      `export { ChatPage } from "@/features/chat/components/ChatPage";
`,
    );

    const checker = new FrontendArchitectureChecker(frontendRoot);
    await checker.checkAllFiles();

    expect(checker.hasViolations).toBe(true);
    expect(checker.getViolations()).toEqual(
      expect.arrayContaining([
        expect.objectContaining({
          violationType: "pages logic file placement",
          importStatement: "(file placement)",
          filePath: path.join("frontend", "src", "pages", "chat", "chatPage.ts"),
        }),
      ]),
    );
  });

  it("does not rely on filename when page file exports a component", async () => {
    const frontendRoot = path.join(tempDir, "frontend");

    await writeSourceFile(frontendRoot, "pages/chat/useChatPageState.ts", "export const ChatPage = () => null;");

    const checker = new FrontendArchitectureChecker(frontendRoot);
    await checker.checkAllFiles();

    expect(checker.getViolations()).not.toEqual(
      expect.arrayContaining([
        expect.objectContaining({
          violationType: "pages logic file placement",
          filePath: path.join("frontend", "src", "pages", "chat", "useChatPageState.ts"),
        }),
      ]),
    );
  });

  it("rejects raw TanStack hooks across direct, renamed, and namespace imports", async () => {
    const frontendRoot = path.join(tempDir, "frontend");

    await writeSourceFile(
      frontendRoot,
      "features/alpha/hooks/useDirect.ts",
      `import { useQuery } from "@tanstack/react-query";
export const useDirect = () => useQuery({ queryKey: ["direct"], queryFn: async () => "ok" });
`,
    );
    await writeSourceFile(
      frontendRoot,
      "features/alpha/hooks/useRenamed.ts",
      `import { useInfiniteQuery as usePages } from "@tanstack/react-query";
export const useRenamed = () => usePages({
  queryKey: ["renamed"],
  queryFn: async () => "ok",
  initialPageParam: undefined,
  getNextPageParam: () => undefined,
});
`,
    );
    await writeSourceFile(
      frontendRoot,
      "features/alpha/hooks/useNamespace.ts",
      `import * as ReactQuery from "@tanstack/react-query";
export const useNamespace = () => ReactQuery.useMutation({ mutationFn: async () => "ok" });
`,
    );
    await writeSourceFile(
      frontendRoot,
      "features/alpha/hooks/useClient.ts",
      `import { useQueryClient } from "@tanstack/react-query";
export const useClient = () => useQueryClient();
`,
    );
    await writeSourceFile(
      frontendRoot,
      "hooks/api/useApiQuery.ts",
      `import { useQuery as useRawQuery } from "@tanstack/react-query";
export const useApiQuery = () => useRawQuery({ queryKey: ["wrapper"], queryFn: async () => "ok" });
`,
    );

    const checker = new FrontendArchitectureChecker(frontendRoot);
    await checker.checkAllFiles();

    const rawHookViolations = checker
      .getViolations()
      .filter((violation) => violation.violationType === "raw TanStack query hook boundary");
    expect(rawHookViolations).toHaveLength(3);
    expect(rawHookViolations.map((violation) => violation.filePath)).toEqual(
      expect.arrayContaining([
        path.join("frontend", "src", "features", "alpha", "hooks", "useDirect.ts"),
        path.join("frontend", "src", "features", "alpha", "hooks", "useRenamed.ts"),
        path.join("frontend", "src", "features", "alpha", "hooks", "useNamespace.ts"),
      ]),
    );
  });

  it("rejects shared-to-feature imports through alias, relative, re-export, and literal dynamic paths", async () => {
    const frontendRoot = path.join(tempDir, "frontend");

    await writeSourceFile(frontendRoot, "features/alpha/components/Feature.tsx", "export const Feature = () => null;");
    await writeSourceFile(
      frontendRoot,
      "hooks/alias.ts",
      `import { Feature } from "@/features/alpha/components/Feature";\n`,
    );
    await writeSourceFile(
      frontendRoot,
      "components/relative.tsx",
      `import { Feature } from "../features/alpha/components/Feature";\n`,
    );
    await writeSourceFile(
      frontendRoot,
      "utils/reexport.ts",
      `export { Feature } from "../features/alpha/components/Feature";\n`,
    );
    await writeSourceFile(
      frontendRoot,
      "types/dynamic.ts",
      `export const load = () => import("../features/alpha/components/Feature");\n`,
    );

    const checker = new FrontendArchitectureChecker(frontendRoot);
    await checker.checkAllFiles();

    expect(checker.getViolations()).toHaveLength(4);
    expect(checker.getViolations().map((violation) => violation.violationType)).toEqual(
      expect.arrayContaining(["hooks → feature", "components → feature", "utils → feature", "types → feature"]),
    );
  });

  it("allows feature composition from App.tsx and pages while rejecting unclassified source imports", async () => {
    const frontendRoot = path.join(tempDir, "frontend");

    await writeSourceFile(frontendRoot, "features/alpha/components/Feature.tsx", "export const Feature = () => null;");
    await writeSourceFile(frontendRoot, "App.tsx", `import { Feature } from "@/features/alpha/components/Feature";\n`);
    await writeSourceFile(
      frontendRoot,
      "pages/feature-page.tsx",
      `import { Feature } from "@/features/alpha/components/Feature";\n`,
    );
    await writeSourceFile(
      frontendRoot,
      "unclassified.ts",
      `import { Feature } from "@/features/alpha/components/Feature";\n`,
    );

    const checker = new FrontendArchitectureChecker(frontendRoot);
    await checker.checkAllFiles();

    expect(checker.getViolations()).toHaveLength(1);
    expect(checker.getViolations()[0]).toEqual(
      expect.objectContaining({
        filePath: path.join("frontend", "src", "unclassified.ts"),
        violationType: "unknown → feature",
      }),
    );
  });

  it("allows direct feature imports from the application route composition root", async () => {
    const frontendRoot = path.join(tempDir, "frontend");

    await writeSourceFile(
      frontendRoot,
      "features/auth/components/ProtectedRoute.tsx",
      "export const ProtectedRoute = () => null;",
    );
    await writeSourceFile(
      frontendRoot,
      "application-route-composition.tsx",
      `import { ProtectedRoute } from "@/features/auth/components/ProtectedRoute";\n`,
    );

    const checker = new FrontendArchitectureChecker(frontendRoot);
    await checker.checkAllFiles();

    expect(checker.getViolations()).toHaveLength(0);
  });

  it("allows tests to import feature providers", async () => {
    const frontendRoot = path.join(tempDir, "frontend");

    await writeSourceFile(
      frontendRoot,
      "features/notifications/NotificationProvider.tsx",
      "export const NotificationProvider = () => null;",
    );
    await writeSourceFile(
      frontendRoot,
      "test/setup.ts",
      `import { NotificationProvider } from "@/features/notifications/NotificationProvider";\n`,
    );

    const checker = new FrontendArchitectureChecker(frontendRoot);
    await checker.checkAllFiles();

    expect(checker.getViolations()).toHaveLength(0);
  });
});

import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { afterEach, describe, expect, it } from "vitest";
import { runCheck } from "./check-frontend-singleton-effects";

const temporaryDirectories: string[] = [];

const createProject = (files: Record<string, string>) => {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), "frontend-singleton-effects-"));
  for (const [relativePath, source] of Object.entries(files)) {
    const filePath = path.join(root, relativePath);
    fs.mkdirSync(path.dirname(filePath), { recursive: true });
    fs.writeFileSync(filePath, source, "utf8");
  }
  temporaryDirectories.push(root);
  return root;
};

describe("check-frontend-singleton-effects", () => {
  afterEach(() => {
    for (const directory of temporaryDirectories) fs.rmSync(directory, { recursive: true, force: true });
    temporaryDirectories.length = 0;
  });

  it("flags the old useAuth singleton subscription shape", () => {
    const root = createProject({
      "frontend/src/hooks/auth/useAuth.ts": `
export const useAuth = () => {
  useEffect(() => {
    const unsubscribe = authRecoveryService.subscribeAuthRequired(() => {});
    return () => unsubscribe();
  }, []);
};
`,
    });
    expect(runCheck(root)).toHaveLength(1);
  });

  it("allows page effect owners with a reasoned owner comment", () => {
    const root = createProject({
      "frontend/src/features/chat/facade/useChatPageEffects.ts": `
export const useChatPageEffects = () => {
  // lint: singleton-effect-owner - page facade owns online retry for the active ChatBoundaryKey
  window.addEventListener("online", () => {});
};
`,
    });
    expect(runCheck(root)).toHaveLength(0);
  });

  it("does not allow owner comments on leaf hooks", () => {
    const root = createProject({
      "frontend/src/hooks/auth/useTokenRefresh.ts": `
export const useTokenRefresh = () => {
  // lint: singleton-effect-owner - auth provider work has not moved yet
  window.addEventListener("online", () => {});
};
`,
    });
    expect(runCheck(root)).toHaveLength(1);
  });

  it("allows reasoned exemptions for staged migrations", () => {
    const root = createProject({
      "frontend/src/hooks/auth/useTokenRefresh.ts": `
export const useTokenRefresh = () => {
  // lint: singleton-effect-exempt - staged AuthProvider migration keeps legacy timer fixture covered
  setInterval(() => {}, 1000);
};
`,
    });
    expect(runCheck(root)).toHaveLength(0);
  });

  it("requires lint comments to include a reason", () => {
    const root = createProject({
      "frontend/src/hooks/auth/useTokenRefresh.ts": `
export const useTokenRefresh = () => {
  // lint: singleton-effect-exempt
  setInterval(() => {}, 1000);
};
`,
    });
    expect(runCheck(root).map((issue) => issue.message)).toEqual([
      expect.stringContaining('requires "lint: singleton-effect-exempt - <reason>"'),
      expect.stringContaining("recurring timer"),
    ]);
  });

  it("does not flag UI-scoped one-shot timers", () => {
    const root = createProject({
      "frontend/src/hooks/resources/useDebounce.ts": `
export const useDebounce = () => {
  setTimeout(() => {}, 100);
};
`,
    });
    expect(runCheck(root)).toHaveLength(0);
  });

  it("flags module-level service singletons in services", () => {
    const root = createProject({
      "frontend/src/services/crossTabEvents.ts": `
export const createCrossTabEventService = () => ({ close() {} });
export const crossTabEvents = createCrossTabEventService();
`,
    });
    expect(runCheck(root).map((issue) => issue.message)).toEqual([
      expect.stringContaining("module-level service singleton"),
    ]);
  });

  it("allows service factories without a module-level singleton", () => {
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
});

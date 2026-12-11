import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { afterEach, describe, expect, it } from "vitest";
import { runCheck } from "./check-chat-history-reconciliation-boundary";

const temporaryDirectories: string[] = [];

const createProject = (files: Record<string, string>) => {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), "chat-history-reconciliation-boundary-"));
  for (const [relativePath, source] of Object.entries(files)) {
    const filePath = path.join(root, relativePath);
    fs.mkdirSync(path.dirname(filePath), { recursive: true });
    fs.writeFileSync(filePath, source, "utf8");
  }
  temporaryDirectories.push(root);
  return root;
};

describe("check-chat-history-reconciliation-boundary", () => {
  afterEach(() => {
    for (const directory of temporaryDirectories) fs.rmSync(directory, { recursive: true, force: true });
    temporaryDirectories.length = 0;
  });

  it("flags a direct invalidateQueries call against CACHE_KEYS.CHAT_HISTORY", () => {
    const root = createProject({
      "frontend/src/features/chat/sessions/someNewCaller.ts": `
export const bypass = (queryClient: unknown, sessionId: unknown) => {
  (queryClient as { invalidateQueries: (options: unknown) => void }).invalidateQueries({
    queryKey: CACHE_KEYS.CHAT_HISTORY(sessionId),
  });
};
`,
    });
    expect(runCheck(root)).toHaveLength(1);
  });

  it("flags a direct refetchQueries call against CACHE_KEYS.CHAT_HISTORY", () => {
    const root = createProject({
      "frontend/src/pages/chat/someNewPage.tsx": `
export const bypass = (queryClient: unknown, sessionId: unknown) => {
  (queryClient as { refetchQueries: (options: unknown) => void }).refetchQueries({
    queryKey: CACHE_KEYS.CHAT_HISTORY(sessionId),
  });
};
`,
    });
    expect(runCheck(root)).toHaveLength(1);
  });

  it("allows calls to unrelated cache keys", () => {
    const root = createProject({
      "frontend/src/features/chat/sessions/someNewCaller.ts": `
export const ok = (queryClient: unknown, sessionId: unknown) => {
  (queryClient as { invalidateQueries: (options: unknown) => void }).invalidateQueries({
    queryKey: CACHE_KEYS.CHAT_SESSIONS,
  });
};
`,
    });
    expect(runCheck(root)).toHaveLength(0);
  });

  it("allows triggerChatHistoryReconciliation itself to call refetchQueries", () => {
    const root = createProject({
      "frontend/src/features/chat/sessions/chatHistoryReconciliationTrigger.ts": `
export const triggerChatHistoryReconciliation = async (queryClient: unknown, sessionId: unknown) => {
  await (queryClient as { refetchQueries: (options: unknown) => Promise<void> }).refetchQueries({
    queryKey: CACHE_KEYS.CHAT_HISTORY(sessionId),
  });
};
`,
    });
    expect(runCheck(root)).toHaveLength(0);
  });

  it("allows the scoped-out deletion/title/cross-tab-sync callers", () => {
    const root = createProject({
      "frontend/src/features/chat/facade/useChatDeletionHandlers.ts": `
export const afterDelete = (queryClient: unknown, sessionId: unknown) => {
  (queryClient as { invalidateQueries: (options: unknown) => void }).invalidateQueries({
    queryKey: CACHE_KEYS.CHAT_HISTORY(sessionId),
  });
};
`,
      "frontend/src/features/chat/sessions/useChatSessionQueries.ts": `
export const afterTitleUpdate = (queryClient: unknown, sessionId: unknown) => {
  (queryClient as { invalidateQueries: (options: unknown) => void }).invalidateQueries({
    queryKey: CACHE_KEYS.CHAT_HISTORY(sessionId),
  });
};
`,
      "frontend/src/features/chat/sessions/useChatCrossTabSessionSync.ts": `
export const onCrossTabEvent = (queryClient: unknown, sessionId: unknown) => {
  (queryClient as { invalidateQueries: (options: unknown) => void }).invalidateQueries({
    queryKey: CACHE_KEYS.CHAT_HISTORY(sessionId),
  });
};
`,
    });
    expect(runCheck(root)).toHaveLength(0);
  });

  it("flags a direct setQueryData call against CACHE_KEYS.CHAT_HISTORY", () => {
    const root = createProject({
      "frontend/src/features/chat/sessions/someNewCaller.ts": `
export const bypass = (queryClient: unknown, sessionId: unknown, data: unknown) => {
  (queryClient as { setQueryData: (key: unknown, data: unknown) => void }).setQueryData(
    CACHE_KEYS.CHAT_HISTORY(sessionId),
    data,
  );
};
`,
    });
    expect(runCheck(root)).toHaveLength(1);
  });

  it("flags a direct setQueriesData call against CACHE_KEYS.CHAT_HISTORY", () => {
    const root = createProject({
      "frontend/src/features/chat/sessions/someNewCaller.ts": `
export const bypass = (queryClient: unknown, sessionId: unknown, data: unknown) => {
  (queryClient as { setQueriesData: (options: unknown, data: unknown) => void }).setQueriesData(
    { queryKey: CACHE_KEYS.CHAT_HISTORY(sessionId) },
    data,
  );
};
`,
    });
    expect(runCheck(root)).toHaveLength(1);
  });

  it("flags invalidateQueries called through a destructured CHAT_HISTORY local identifier", () => {
    const root = createProject({
      "frontend/src/features/chat/sessions/someNewCaller.ts": `
const { CHAT_HISTORY } = CACHE_KEYS;

export const bypass = (queryClient: unknown, sessionId: unknown) => {
  (queryClient as { invalidateQueries: (options: unknown) => void }).invalidateQueries({
    queryKey: CHAT_HISTORY(sessionId),
  });
};
`,
    });
    expect(runCheck(root)).toHaveLength(1);
  });

  it("flags setQueryData called through a renamed destructured CHAT_HISTORY local identifier", () => {
    const root = createProject({
      "frontend/src/features/chat/sessions/someNewCaller.ts": `
const { CHAT_HISTORY: chatHistoryKey } = CACHE_KEYS;

export const bypass = (queryClient: unknown, sessionId: unknown, data: unknown) => {
  (queryClient as { setQueryData: (key: unknown, data: unknown) => void }).setQueryData(
    chatHistoryKey(sessionId),
    data,
  );
};
`,
    });
    expect(runCheck(root)).toHaveLength(1);
  });

  it("allows setQueryData in the allow-listed sessionCacheSync post-save boundary", () => {
    const root = createProject({
      "frontend/src/features/chat/sessions/sessionCacheSync.ts": `
export const syncCanonicalHistoryCache = (queryClient: unknown, sessionId: unknown, data: unknown) => {
  (queryClient as { setQueryData: (key: unknown, data: unknown) => void }).setQueryData(
    CACHE_KEYS.CHAT_HISTORY(sessionId),
    data,
  );
};
`,
    });
    expect(runCheck(root)).toHaveLength(0);
  });

  it("allows a destructured local identifier unrelated to CHAT_HISTORY", () => {
    const root = createProject({
      "frontend/src/features/chat/sessions/someNewCaller.ts": `
const { CHAT_SESSIONS } = CACHE_KEYS;

export const ok = (queryClient: unknown) => {
  (queryClient as { invalidateQueries: (options: unknown) => void }).invalidateQueries({
    queryKey: CHAT_SESSIONS,
  });
};
`,
    });
    expect(runCheck(root)).toHaveLength(0);
  });

  it("allows test files to call invalidateQueries against CHAT_HISTORY", () => {
    const root = createProject({
      "frontend/src/features/chat/sessions/someCaller.test.ts": `
export const bypass = (queryClient: unknown, sessionId: unknown) => {
  (queryClient as { invalidateQueries: (options: unknown) => void }).invalidateQueries({
    queryKey: CACHE_KEYS.CHAT_HISTORY(sessionId),
  });
};
`,
    });
    expect(runCheck(root)).toHaveLength(0);
  });

  it("returns no issues when the chat feature directories do not exist", () => {
    const root = fs.mkdtempSync(path.join(os.tmpdir(), "chat-history-reconciliation-boundary-"));
    temporaryDirectories.push(root);
    expect(runCheck(root)).toHaveLength(0);
  });

  describe("single owner entrypoint", () => {
    it("flags a second production caller importing enqueueReconciliationTrigger", () => {
      const root = createProject({
        "frontend/src/features/chat/facade/someSecondOwner.ts": `
import { enqueueReconciliationTrigger } from "../sessions/runtimeReconciliationFacade";
export const bypass = () => enqueueReconciliationTrigger();
`,
      });
      expect(runCheck(root).some((issue) => issue.message.includes("single production owner"))).toBe(true);
    });

    it("flags a second production caller importing runReconciliationTrigger", () => {
      const root = createProject({
        "frontend/src/features/chat/facade/someSecondOwner.ts": `
import { runReconciliationTrigger } from "../sessions/runtimeReconciliationFacade";
export const bypass = () => runReconciliationTrigger();
`,
      });
      expect(runCheck(root).some((issue) => issue.message.includes("single production owner"))).toBe(true);
    });

    it("allows the single owner entrypoint file itself to import the facade's episode-starting exports", () => {
      const root = createProject({
        "frontend/src/features/chat/sessions/runtimeHistoryQueries.ts": `
import { runReconciliationTrigger } from "./runtimeReconciliationFacade";
export const ok = () => runReconciliationTrigger();
`,
      });
      expect(runCheck(root)).toHaveLength(0);
    });

    it("allows importing unrelated exports from the facade module outside the entrypoint file", () => {
      const root = createProject({
        "frontend/src/features/chat/facade/someOtherCaller.ts": `
import { cancelReconciliation } from "../sessions/runtimeReconciliationFacade";
export const ok = () => cancelReconciliation();
`,
      });
      expect(runCheck(root)).toHaveLength(0);
    });
  });

  describe("single transport owner", () => {
    it("flags a second file referencing chatSessionService.getRuntimeHistory", () => {
      const root = createProject({
        "frontend/src/features/chat/facade/someSecondTransportOwner.ts": `
import { chatSessionService } from "../sessions/chatSessionService";
export const bypass = (sessionId: unknown) => chatSessionService.getRuntimeHistory(sessionId);
`,
      });
      expect(runCheck(root).some((issue) => issue.message.includes("single production transport owner"))).toBe(true);
    });

    it("allows the facade file itself to reference getRuntimeHistory", () => {
      const root = createProject({
        "frontend/src/features/chat/sessions/runtimeReconciliationFacade.ts": `
import { chatSessionService } from "./chatSessionService";
export const ok = (sessionId: unknown) => chatSessionService.getRuntimeHistory(sessionId);
`,
      });
      expect(runCheck(root)).toHaveLength(0);
    });
  });

  describe("forbidden legacy reconciliation module", () => {
    it("flags an import from a module named runtimeHistoryReconciliation", () => {
      const root = createProject({
        "frontend/src/features/chat/sessions/someCaller.ts": `
import { reconcileRuntimeHistory } from "./runtimeHistoryReconciliation";
export const bypass = () => reconcileRuntimeHistory();
`,
      });
      expect(runCheck(root).some((issue) => issue.message.includes("forbidden legacy reconciliation module"))).toBe(
        true,
      );
    });

    it("allows an import from the current facade module", () => {
      const root = createProject({
        "frontend/src/features/chat/sessions/someCaller.ts": `
import { cancelReconciliation } from "./runtimeReconciliationFacade";
export const ok = () => cancelReconciliation();
`,
      });
      expect(runCheck(root)).toHaveLength(0);
    });
  });

  describe("no unconditional apply ack", () => {
    it("flags an apply callback that returns { accepted: true } without reading its payload", () => {
      const root = createProject({
        "frontend/src/features/chat/sessions/someCaller.ts": `
export const bypass = () =>
  runReconciliationTrigger(sessionId, reason, {
    apply: () => ({ accepted: true }),
  });
`,
      });
      expect(runCheck(root).some((issue) => issue.message.includes("unconditional-ack literal"))).toBe(true);
    });

    it("allows an apply callback that forwards its payload to a real commit check", () => {
      const root = createProject({
        "frontend/src/features/chat/sessions/someCaller.ts": `
export const ok = () =>
  runReconciliationTrigger(sessionId, reason, {
    apply: (payload) => requestRuntimeHistoryApply(sessionId, payload),
  });
`,
      });
      expect(runCheck(root)).toHaveLength(0);
    });

    it("allows an apply callback returning a non-literal accepted value without reading its payload", () => {
      const root = createProject({
        "frontend/src/features/chat/sessions/someCaller.ts": `
export const ok = () =>
  runReconciliationTrigger(sessionId, reason, {
    apply: () => computeAckFromGlobalState(),
  });
`,
      });
      expect(runCheck(root)).toHaveLength(0);
    });
  });
});

import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { runCheck } from "./check-chat-save-boundary";

describe("check-chat-save-boundary", () => {
  let testDir: string;
  let chatDir: string;

  const writeChatFile = (relativePath: string, content: string) => {
    const file = path.join(chatDir, relativePath);
    fs.mkdirSync(path.dirname(file), { recursive: true });
    fs.writeFileSync(file, content, "utf8");
  };

  beforeEach(() => {
    testDir = fs.mkdtempSync(path.join(os.tmpdir(), "chat-save-boundary-"));
    chatDir = path.join(testDir, "frontend", "src", "features", "chat");
    fs.mkdirSync(chatDir, { recursive: true });
  });

  afterEach(() => {
    fs.rmSync(testDir, { recursive: true, force: true });
  });

  it("reports direct save API imports outside the allowed boundaries", () => {
    writeChatFile(
      "facade/bad.ts",
      `
import { saveChatSessionApiSessionsPost } from "@/types/api/sdk.gen";

export const save = () => saveChatSessionApiSessionsPost({ client: apiClient, body: {} });
`,
    );

    const issues = runCheck(testDir);

    expect(issues).toHaveLength(2);
    expect(issues[0]?.message).toContain("save payload boundary");
  });

  it("allows chatSessionService to own normal save API calls", () => {
    writeChatFile(
      "sessions/chatSessionService.ts",
      `
import { saveChatSessionApiSessionsPost } from "@/types/api/sdk.gen";

export const save = () => saveChatSessionApiSessionsPost({ client: apiClient, body: {} });
`,
    );

    expect(runCheck(testDir)).toHaveLength(0);
  });

  it("allows import to call the save API through the canonical payload helper", () => {
    writeChatFile(
      "import-export/useChatImport.ts",
      `
import { saveChatSessionApiSessionsPost } from "@/types/api/sdk.gen";

export const save = () => saveChatSessionApiSessionsPost({ client: apiClient, body: {} });
`,
    );

    expect(runCheck(testDir)).toHaveLength(0);
  });

  it("excludes test files", () => {
    writeChatFile(
      "sessions/chatSessionService.save.test.ts",
      `
import { saveChatSessionApiSessionsPost } from "@/types/api/sdk.gen";

expect(saveChatSessionApiSessionsPost).toHaveBeenCalled();
`,
    );

    expect(runCheck(testDir)).toHaveLength(0);
  });

  it("reports UI image part builders that return request-only ImagePart", () => {
    writeChatFile(
      "hooks/useImageAttachment.ts",
      `
import type { ImagePart } from "@/types/api/types.gen";

export const useImageAttachment = () => {
  const buildImageParts = useCallback((): ImagePart[] => [], []);
  return { buildImageParts };
};
`,
    );
    writeChatFile(
      "messages/hooks/messageEditAttachmentUtils.ts",
      `
import type { ImagePart } from "@/types/api/types.gen";

export const pendingEditImageToPart = (): ImagePart => ({ type: "image" });
`,
    );

    const issues = runCheck(testDir);

    expect(issues).toHaveLength(2);
    expect(issues[0]?.message).toContain("request-only ImagePart");
    expect(issues[1]?.message).toContain("request-only ImagePart");
  });

  it("allows UI image part builders to return renderable image part types", () => {
    writeChatFile(
      "hooks/useImageAttachment.ts",
      `
import type { LocalImagePartWithRepresentations } from "@/types/chat";

export const useImageAttachment = () => {
  const buildImageParts = useCallback((): LocalImagePartWithRepresentations[] => [], []);
  return { buildImageParts };
};
`,
    );
    writeChatFile(
      "messages/hooks/useMessageEditAttachments.ts",
      `
import type { RenderableImagePart } from "@/types/chat";

export const useMessageEditAttachments = () => {
  const buildImageParts = useCallback(async (): Promise<RenderableImagePart[] | null> => [], []);
  return { buildImageParts };
};
`,
    );

    expect(runCheck(testDir)).toHaveLength(0);
  });

  it("reports saveable allMessages built directly from flattenChatTree(chatTree)", () => {
    writeChatFile(
      "facade/useChatPageState.ts",
      `
import { flattenChatTree } from "@/features/chat/messages/tree";

export const useChatPageState = (chatTree) => {
  const allMessages = useMemo(() => flattenChatTree(chatTree), [chatTree]);
  return { allMessages };
};
`,
    );

    const issues = runCheck(testDir);

    expect(issues).toHaveLength(1);
    expect(issues[0]?.message).toContain("selectSaveableMessages");
  });

  it("allows flattenChatTree outside the chat save boundary", () => {
    writeChatFile(
      "utils/treeBuilder.performance.ts",
      `
import { flattenChatTree } from "@/features/chat/messages/tree";

export const measure = (tree) => flattenChatTree(tree).length;
`,
    );

    expect(runCheck(testDir)).toHaveLength(0);
  });

  it("reports auto-save success handlers without stale-result guards", () => {
    writeChatFile(
      "facade/useChatPageEffects.autoSave.ts",
      `
export const useAutoSaveEffect = () => {
  const applySaveSuccess = useCallback((job, result) => {
    setCurrentSessionId(result.session.id);
  }, []);

  const executeDirtySaveRetry = useCallback(() => {
    const retryJob = {};
    runSerializedChatSave(retryJob.boundaryKey, () => save()).then((result) => {
      applySaveSuccess(retryJob, result);
    });
  }, []);

  const handleSaveSuccess = (result) => {
    applySaveSuccess(saveJob, result);
  };

  const handleSaveError = (error) => {
    dirtySaveJobRef.current = { error };
  };
};
`,
    );

    const issues = runCheck(testDir);

    expect(issues).toHaveLength(4);
    expect(issues.map((issue) => issue.message)).toEqual(
      expect.arrayContaining([
        expect.stringContaining("isRouteStillEligibleForJob"),
        expect.stringContaining("isCurrentJob"),
        expect.stringContaining("handleSaveSuccess must compare saveRequestId"),
        expect.stringContaining("handleSaveError must compare saveRequestId"),
      ]),
    );
  });

  it("allows auto-save handlers with route, job, and request id stale-result guards", () => {
    writeChatFile(
      "facade/useChatPageEffects.autoSave.ts",
      `
export const useAutoSaveEffect = () => {
  const applySaveSuccess = useCallback((job, result) => {
    if (!isRouteStillEligibleForJob(job)) {
      return;
    }
    setCurrentSessionId(result.session.id);
  }, []);

  const executeDirtySaveRetry = useCallback(() => {
    const retryJob = {};
    runSerializedChatSave(retryJob.boundaryKey, () => save()).then((result) => {
      if (!isCurrentJob(retryJob)) {
        return;
      }
      applySaveSuccess(retryJob, result);
    });
  }, []);

  const handleSaveSuccess = (result) => {
    if (saveRequestId !== autoSaveRequestIdRef.current) {
      return;
    }
    applySaveSuccess(saveJob, result);
  };

  const handleSaveError = (error) => {
    if (autoSaveRequestIdRef.current !== saveRequestId) {
      return;
    }
    dirtySaveJobRef.current = { error };
  };
};
`,
    );

    expect(runCheck(testDir)).toHaveLength(0);
  });
});

import { renderHook } from "@testing-library/react";
import type { TFunction } from "i18next";
import i18next from "i18next";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { buildChatTreeFromMessages } from "@/features/chat/messages/tree";
import { buildMessageId, buildSessionId } from "@/test/utils/semantic-type-builders";
import { createAssistantMessage, createUserMessage } from "@/types/chat";
import { useChatPageActions } from "./ChatPageActions";

vi.mock("@/utils/clipboard", () => ({
  copyToClipboard: vi.fn(),
}));

import { copyToClipboard } from "@/utils/clipboard";

const mockCopyToClipboard = vi.mocked(copyToClipboard);

const makeT = (): TFunction => {
  const instance = i18next.createInstance();
  void instance.init({ lng: "en", resources: { en: { translation: {} } } });
  return instance.t;
};

describe("useChatPageActions", () => {
  const handleSuccess = vi.fn();
  const handleError = vi.fn();
  const exportChat = vi.fn();

  beforeEach(() => {
    handleSuccess.mockClear();
    handleError.mockClear();
    exportChat.mockClear();
    mockCopyToClipboard.mockClear();
  });

  describe("exportChatHistory", () => {
    it("passes sessionTitle when available (non-temp mode)", async () => {
      exportChat.mockResolvedValue(undefined);
      const msg = createUserMessage("hello");
      const tree = buildChatTreeFromMessages([msg]);

      const { result } = renderHook(() =>
        useChatPageActions({
          allMessages: [msg],
          chatTree: tree,
          activeMessageId: msg.id,
          exportChat,
          currentSessionId: buildSessionId("sess-1"),
          tempChatTitle: null,
          sessionTitle: "My Session",
          isTempMode: false,
          t: makeT(),
          handleSuccess,
          handleError,
        }),
      );

      await result.current.exportChatHistory();

      expect(exportChat).toHaveBeenCalledWith([msg], buildSessionId("sess-1"), "My Session", msg.id);
    });

    it("passes tempChatTitle when sessionTitle is null", async () => {
      exportChat.mockResolvedValue(undefined);
      const msg = createUserMessage("hello");
      const tree = buildChatTreeFromMessages([msg]);

      const { result } = renderHook(() =>
        useChatPageActions({
          allMessages: [msg],
          chatTree: tree,
          activeMessageId: msg.id,
          exportChat,
          currentSessionId: undefined,
          tempChatTitle: "Temp Title",
          sessionTitle: null,
          isTempMode: true,
          t: makeT(),
          handleSuccess,
          handleError,
        }),
      );

      await result.current.exportChatHistory();

      expect(exportChat).toHaveBeenCalledWith([msg], null, "Temp Title", msg.id);
    });

    it("passes null title when both sessionTitle and tempChatTitle are null", async () => {
      exportChat.mockResolvedValue(undefined);
      const msg = createUserMessage("hello");
      const tree = buildChatTreeFromMessages([msg]);

      const { result } = renderHook(() =>
        useChatPageActions({
          allMessages: [msg],
          chatTree: tree,
          activeMessageId: msg.id,
          exportChat,
          currentSessionId: buildSessionId("sess-2"),
          tempChatTitle: null,
          sessionTitle: null,
          isTempMode: false,
          t: makeT(),
          handleSuccess,
          handleError,
        }),
      );

      await result.current.exportChatHistory();

      expect(exportChat).toHaveBeenCalledWith([msg], buildSessionId("sess-2"), null, msg.id);
    });

    it("routes export failures through the chat error handler", async () => {
      const error = new Error("export failed");
      exportChat.mockRejectedValue(error);
      const msg = createUserMessage("hello");
      const tree = buildChatTreeFromMessages([msg]);

      const { result } = renderHook(() =>
        useChatPageActions({
          allMessages: [msg],
          chatTree: tree,
          activeMessageId: msg.id,
          exportChat,
          currentSessionId: buildSessionId("sess-3"),
          tempChatTitle: null,
          sessionTitle: "Session",
          isTempMode: false,
          t: makeT(),
          handleSuccess,
          handleError,
        }),
      );

      await result.current.exportChatHistory();

      expect(handleError).toHaveBeenCalledWith(error, "chat.actions.exportFailedRetry");
    });
  });

  describe("copyMessageContent", () => {
    it("calls handleSuccess with chat.copied on success", async () => {
      mockCopyToClipboard.mockResolvedValue(undefined);
      const tree = buildChatTreeFromMessages([]);

      const { result } = renderHook(() =>
        useChatPageActions({
          allMessages: [],
          chatTree: tree,
          activeMessageId: null,
          exportChat,
          currentSessionId: undefined,
          tempChatTitle: null,
          sessionTitle: null,
          isTempMode: false,
          t: makeT(),
          handleSuccess,
          handleError,
        }),
      );

      await result.current.copyMessageContent("some content");

      expect(mockCopyToClipboard).toHaveBeenCalledWith("some content");
      expect(handleSuccess).toHaveBeenCalledWith("chat.copied");
      expect(handleError).not.toHaveBeenCalled();
    });

    it("calls handleError on clipboard failure", async () => {
      const err = new Error("clipboard denied");
      mockCopyToClipboard.mockRejectedValue(err);
      const tree = buildChatTreeFromMessages([]);

      const { result } = renderHook(() =>
        useChatPageActions({
          allMessages: [],
          chatTree: tree,
          activeMessageId: null,
          exportChat,
          currentSessionId: undefined,
          tempChatTitle: null,
          sessionTitle: null,
          isTempMode: false,
          t: makeT(),
          handleSuccess,
          handleError,
        }),
      );

      await result.current.copyMessageContent("text");

      expect(handleError).toHaveBeenCalledWith(err, "Failed to copy message");
      expect(handleSuccess).not.toHaveBeenCalled();
    });
  });

  describe("copyBranchContent", () => {
    it("uses temp title in H1 for temp mode", async () => {
      mockCopyToClipboard.mockResolvedValue(undefined);
      const u = createUserMessage("hello", null);
      const a = createAssistantMessage(buildMessageId("a1"), u.id);
      const tree = buildChatTreeFromMessages([u, a]);

      const { result } = renderHook(() =>
        useChatPageActions({
          allMessages: [u, a],
          chatTree: tree,
          activeMessageId: a.id,
          exportChat,
          currentSessionId: undefined,
          tempChatTitle: "Temp Chat",
          sessionTitle: null,
          isTempMode: true,
          t: makeT(),
          handleSuccess,
          handleError,
        }),
      );

      await result.current.copyBranchContent();

      const copied = mockCopyToClipboard.mock.calls[0]?.[0];
      expect(copied).toMatch(/^# Temp Chat\n/);
    });

    it("uses chat.actions.newTempChat key when tempChatTitle is null in temp mode", async () => {
      mockCopyToClipboard.mockResolvedValue(undefined);
      const u = createUserMessage("hi", null);
      const tree = buildChatTreeFromMessages([u]);

      const { result } = renderHook(() =>
        useChatPageActions({
          allMessages: [u],
          chatTree: tree,
          activeMessageId: u.id,
          exportChat,
          currentSessionId: undefined,
          tempChatTitle: null,
          sessionTitle: null,
          isTempMode: true,
          t: makeT(),
          handleSuccess,
          handleError,
        }),
      );

      await result.current.copyBranchContent();

      const copied = mockCopyToClipboard.mock.calls[0]?.[0];
      expect(copied).toMatch(/^# chat\.actions\.newTempChat\n/);
    });

    it("omits H1 when sessionTitle is empty string in normal mode", async () => {
      mockCopyToClipboard.mockResolvedValue(undefined);
      const u = createUserMessage("hello", null);
      const tree = buildChatTreeFromMessages([u]);

      const { result } = renderHook(() =>
        useChatPageActions({
          allMessages: [u],
          chatTree: tree,
          activeMessageId: u.id,
          exportChat,
          currentSessionId: buildSessionId("s1"),
          tempChatTitle: null,
          sessionTitle: "",
          isTempMode: false,
          t: makeT(),
          handleSuccess,
          handleError,
        }),
      );

      await result.current.copyBranchContent();

      const copied = mockCopyToClipboard.mock.calls[0]?.[0];
      expect(copied).not.toMatch(/^# /);
    });

    it("adjusts markdown headings by +2 levels (max ######)", async () => {
      mockCopyToClipboard.mockResolvedValue(undefined);
      const u = createUserMessage("# H1\n## H2\n##### H5\n###### H6", null);
      const tree = buildChatTreeFromMessages([u]);

      const { result } = renderHook(() =>
        useChatPageActions({
          allMessages: [u],
          chatTree: tree,
          activeMessageId: u.id,
          exportChat,
          currentSessionId: undefined,
          tempChatTitle: null,
          sessionTitle: "Title",
          isTempMode: false,
          t: makeT(),
          handleSuccess,
          handleError,
        }),
      );

      await result.current.copyBranchContent();

      const copied = mockCopyToClipboard.mock.calls[0]?.[0];
      expect(copied).toContain("### H1");
      expect(copied).toContain("#### H2");
      expect(copied).toContain("###### H5");
      expect(copied).toContain("###### H6");
    });

    it("calls handleError on clipboard failure in copyBranchContent", async () => {
      const err = new Error("failed");
      mockCopyToClipboard.mockRejectedValue(err);
      const u = createUserMessage("hi", null);
      const tree = buildChatTreeFromMessages([u]);

      const { result } = renderHook(() =>
        useChatPageActions({
          allMessages: [u],
          chatTree: tree,
          activeMessageId: u.id,
          exportChat,
          currentSessionId: undefined,
          tempChatTitle: null,
          sessionTitle: "T",
          isTempMode: false,
          t: makeT(),
          handleSuccess,
          handleError,
        }),
      );

      await result.current.copyBranchContent();

      expect(handleError).toHaveBeenCalledWith(err, "Failed to copy branch content");
    });

    it("calls handleSuccess with chat.branchNavigator.copySuccess on success", async () => {
      mockCopyToClipboard.mockResolvedValue(undefined);
      const u = createUserMessage("hi", null);
      const tree = buildChatTreeFromMessages([u]);

      const { result } = renderHook(() =>
        useChatPageActions({
          allMessages: [u],
          chatTree: tree,
          activeMessageId: u.id,
          exportChat,
          currentSessionId: undefined,
          tempChatTitle: null,
          sessionTitle: "T",
          isTempMode: false,
          t: makeT(),
          handleSuccess,
          handleError,
        }),
      );

      await result.current.copyBranchContent();

      expect(handleSuccess).toHaveBeenCalledWith("chat.branchNavigator.copySuccess");
    });
  });
});

import { act, renderHook } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { extractDisplayText } from "@/features/chat/messages/components/messageItemUtils";
import { buildMessageId, buildPartId } from "@/test/utils/semantic-type-builders";
import { createAssistantMessage, createUserMessage } from "@/types/chat";
import { type MessageId, trustedTokenCount } from "@/types/semantic-types.gen";
import { useChatState } from "./useChatState";

const assertId = (value: MessageId | null): MessageId => {
  if (!value) throw new Error("Expected message id to be defined");
  return value;
};

describe("useChatState - stream buffer", () => {
  it("exposes the stream buffer count only for an opted-in memory audit", () => {
    const originalUrl = window.location.href;
    window.history.replaceState({}, "", "/chat?memory-audit=1");
    const { result, unmount } = renderHook(() => useChatState());

    expect(document.documentElement.dataset.memoryAuditStreamBufferCount).toBe("0");

    act(() => {
      result.current.updateMessageContent(buildMessageId("audit-assistant"), "partial");
    });

    expect(document.documentElement.dataset.memoryAuditStreamBufferCount).toBe("1");
    unmount();
    expect(document.documentElement).not.toHaveAttribute("data-memory-audit-stream-buffer-count");
    window.history.replaceState({}, "", originalUrl);
  });

  it("exposes logical payload sizes separately from the virtualized DOM", () => {
    const originalUrl = window.location.href;
    window.history.replaceState({}, "", "/chat?memory-audit=1");
    const { result, unmount } = renderHook(() => useChatState());
    const user = createUserMessage("hello");
    const assistant = createAssistantMessage(buildMessageId("audit-assistant"), user.id!);

    act(() => {
      result.current.addMessage(user);
      result.current.addMessage(assistant);
      result.current.updateMessageContent(assistant.id!, "partial");
    });

    expect(document.documentElement.dataset.memoryAuditChatTreeMessageCount).toBe("2");
    expect(document.documentElement.dataset.memoryAuditChatTreeTextBytes).toBe("5");
    expect(document.documentElement.dataset.memoryAuditVisibleMessageCount).toBe("2");
    expect(document.documentElement.dataset.memoryAuditVisibleMessageTextBytes).toBe("12");
    expect(document.documentElement.dataset.memoryAuditStreamBufferContentBytes).toBe("7");
    expect(document.documentElement.dataset.memoryAuditStreamBufferReasoningBytes).toBe("0");

    unmount();
    window.history.replaceState({}, "", originalUrl);
  });

  describe("updateMessageContent during streaming", () => {
    it("should not mutate chatTree reference when message exists in nodeMap", () => {
      const { result } = renderHook(() => useChatState());
      const msg = createAssistantMessage(buildMessageId("assistant-1"));

      act(() => {
        result.current.addMessage(msg);
      });

      const treeBefore = result.current.chatTree;

      act(() => {
        result.current.updateMessageContent(buildMessageId("assistant-1"), "chunk 1");
      });

      expect(result.current.chatTree).toBe(treeBefore);
    });

    it("should reflect content updates in messages via overlay", () => {
      const { result } = renderHook(() => useChatState());
      const msg = createAssistantMessage(buildMessageId("assistant-1"));

      act(() => {
        result.current.addMessage(msg);
      });

      act(() => {
        result.current.updateMessageContent(buildMessageId("assistant-1"), "chunk 1");
      });

      expect(extractDisplayText(result.current.messages[0])).toBe("chunk 1");

      act(() => {
        result.current.updateMessageContent(buildMessageId("assistant-1"), "chunk 1 chunk 2");
      });

      expect(extractDisplayText(result.current.messages[0])).toBe("chunk 1 chunk 2");
    });

    it("should reflect content updates in saveableMessages", () => {
      const { result } = renderHook(() => useChatState());
      const msg = createAssistantMessage(buildMessageId("assistant-1"));

      act(() => {
        result.current.addMessage(msg);
        result.current.updateMessageContent(buildMessageId("assistant-1"), "saveable partial");
      });

      expect(extractDisplayText(result.current.saveableMessages[0])).toBe("saveable partial");
    });

    it("should not modify chatTree content during streaming chunks", () => {
      const { result } = renderHook(() => useChatState());
      const msg = createAssistantMessage(buildMessageId("assistant-1"));

      act(() => {
        result.current.addMessage(msg);
      });

      act(() => {
        result.current.updateMessageContent(buildMessageId("assistant-1"), "accumulated");
      });

      const node = result.current.chatTree.nodeMap.get(buildMessageId("assistant-1"));
      expect(node ? extractDisplayText(node.message) : undefined).toBe("");
    });
  });

  describe("updateMessageReasoning during streaming", () => {
    it("should not mutate chatTree reference when message exists in nodeMap", () => {
      const { result } = renderHook(() => useChatState());
      const msg = createAssistantMessage(buildMessageId("assistant-1"));

      act(() => {
        result.current.addMessage(msg);
      });

      const treeBefore = result.current.chatTree;

      act(() => {
        result.current.updateMessageReasoning(buildMessageId("assistant-1"), "thinking...");
      });

      expect(result.current.chatTree).toBe(treeBefore);
    });

    it("should reflect reasoning updates in messages via overlay", () => {
      const { result } = renderHook(() => useChatState());
      const msg = createAssistantMessage(buildMessageId("assistant-1"));

      act(() => {
        result.current.addMessage(msg);
      });

      act(() => {
        result.current.updateMessageReasoning(buildMessageId("assistant-1"), "step 1");
      });

      expect(result.current.messages[0].parts).toContainEqual({ type: "reasoning", thinking: "step 1" });

      act(() => {
        result.current.updateMessageReasoning(buildMessageId("assistant-1"), "step 1 step 2");
      });

      expect(result.current.messages[0].parts).toContainEqual({ type: "reasoning", thinking: "step 1 step 2" });
    });

    it("should expose reasoning-only partials in saveableMessages without requiring answer text", () => {
      const { result } = renderHook(() => useChatState());
      const msg = createAssistantMessage(buildMessageId("assistant-1"));

      act(() => {
        result.current.addMessage(msg);
        result.current.updateMessageReasoning(buildMessageId("assistant-1"), "reasoning only");
      });

      expect(result.current.saveableMessages[0].parts).toEqual([
        expect.objectContaining({ type: "reasoning", thinking: "reasoning only" }),
      ]);
    });
  });

  describe("content and reasoning together", () => {
    it("should overlay both content and reasoning independently", () => {
      const { result } = renderHook(() => useChatState());
      const msg = createAssistantMessage(buildMessageId("assistant-1"));

      act(() => {
        result.current.addMessage(msg);
      });

      act(() => {
        result.current.updateMessageContent(buildMessageId("assistant-1"), "hello");
        result.current.updateMessageReasoning(buildMessageId("assistant-1"), "thinking");
      });

      expect(extractDisplayText(result.current.messages[0])).toBe("hello");
      expect(result.current.messages[0].parts).toContainEqual({ type: "reasoning", thinking: "thinking" });
    });
  });

  describe("finishStreaming", () => {
    it("should flush buffer content into chatTree atomically", () => {
      const { result } = renderHook(() => useChatState());
      const msg = createAssistantMessage(buildMessageId("assistant-1"));

      act(() => {
        result.current.addMessage(msg);
        result.current.updateMessageContent(buildMessageId("assistant-1"), "final content");
        result.current.updateMessageReasoning(buildMessageId("assistant-1"), "final reasoning");
      });

      act(() => {
        result.current.finishStreaming(buildMessageId("assistant-1"), {
          generation_request: { model: "test-model" },
          generation_result: { token_usage: { total_tokens: trustedTokenCount(50) } },
        });
      });

      const node = result.current.chatTree.nodeMap.get(buildMessageId("assistant-1"));
      expect(node ? extractDisplayText(node.message) : undefined).toBe("final content");
      expect(node?.message.isStreaming).toBe(false);
      expect(node?.message.parts).toContainEqual(
        expect.objectContaining({ type: "reasoning", thinking: "final reasoning" }),
      );
      expect(node?.message.generation_request?.model).toBe("test-model");
    });

    it("should remove buffer after finishStreaming", () => {
      const { result } = renderHook(() => useChatState());
      const msg = createAssistantMessage(buildMessageId("assistant-1"));

      act(() => {
        result.current.addMessage(msg);
        result.current.updateMessageContent(buildMessageId("assistant-1"), "done");
      });

      act(() => {
        result.current.finishStreaming(buildMessageId("assistant-1"), {
          generation_request: { model: "gpt-4" },
        });
      });

      // After finish, messages should come from chatTree (no overlay), content stable
      expect(extractDisplayText(result.current.messages[0])).toBe("done");
      expect(result.current.messages[0].isStreaming).toBe(false);
    });

    it("should flush buffer reasoning into parts", () => {
      const { result } = renderHook(() => useChatState());
      const msg = createAssistantMessage(buildMessageId("assistant-1"));

      act(() => {
        result.current.addMessage(msg);
        result.current.updateMessageReasoning(buildMessageId("assistant-1"), "client reasoning");
      });

      act(() => {
        result.current.finishStreaming(buildMessageId("assistant-1"), {
          generation_request: { model: "m" },
        });
      });

      expect(result.current.chatTree.nodeMap.get(buildMessageId("assistant-1"))?.message.parts).toContainEqual(
        expect.objectContaining({ type: "reasoning", thinking: "client reasoning" }),
      );
    });

    it("should increment generationFinalizedVersion after finishStreaming", () => {
      const { result } = renderHook(() => useChatState());
      const msg = createAssistantMessage(buildMessageId("assistant-1"));

      act(() => {
        result.current.addMessage(msg);
        result.current.updateMessageContent(buildMessageId("assistant-1"), "done");
      });

      expect(result.current.generationFinalizedVersion).toBe(0);

      act(() => {
        result.current.finishStreaming(buildMessageId("assistant-1"), {
          generation_result: { finish_reason: "aborted" },
        });
      });

      expect(result.current.generationFinalizedVersion).toBe(1);
    });
  });

  describe("buffer cleanup on message removal", () => {
    it("should discard buffer when removeMessage is called", () => {
      const { result } = renderHook(() => useChatState());
      const user = createUserMessage("hello");
      const userId = assertId(user.id);
      const msg = createAssistantMessage(buildMessageId("assistant-1"), userId);

      act(() => {
        result.current.addMessage(user);
        result.current.addMessage(msg);
        result.current.updateMessageContent(buildMessageId("assistant-1"), "partial");
      });

      act(() => {
        result.current.removeMessage(buildMessageId("assistant-1"));
      });

      expect(result.current.messages.find((m) => m.id === buildMessageId("assistant-1"))).toBeUndefined();
    });

    it("should discard buffer when clearAllMessages is called", () => {
      const { result } = renderHook(() => useChatState());
      const msg = createAssistantMessage(buildMessageId("assistant-1"));

      act(() => {
        result.current.addMessage(msg);
        result.current.updateMessageContent(buildMessageId("assistant-1"), "partial");
      });

      act(() => {
        result.current.clearAllMessages();
      });

      expect(result.current.messages).toHaveLength(0);
    });

    it("should discard buffer when loadMessages is called", () => {
      const { result } = renderHook(() => useChatState());
      const msg = createAssistantMessage(buildMessageId("assistant-1"));

      act(() => {
        result.current.addMessage(msg);
        result.current.updateMessageContent(buildMessageId("assistant-1"), "partial");
      });

      const newUser = createUserMessage("fresh start");
      act(() => {
        result.current.loadMessages([newUser]);
      });

      expect(result.current.messages).toHaveLength(1);
      expect(result.current.messages[0].id).toBe(newUser.id);
    });

    it("should discard buffer when loadChatHistory is called", () => {
      const { result } = renderHook(() => useChatState());
      const msg = createAssistantMessage(buildMessageId("assistant-1"));

      act(() => {
        result.current.addMessage(msg);
        result.current.updateMessageContent(buildMessageId("assistant-1"), "partial");
      });

      act(() => {
        result.current.loadChatHistory([]);
      });

      expect(result.current.messages).toHaveLength(0);
    });

    it("should discard buffer when resetState is called", () => {
      const { result } = renderHook(() => useChatState());
      const msg = createAssistantMessage(buildMessageId("assistant-1"));

      act(() => {
        result.current.addMessage(msg);
        result.current.updateMessageContent(buildMessageId("assistant-1"), "partial");
      });

      act(() => {
        result.current.resetState();
      });

      // chatTree still has message but buffer is gone; content reverts to chatTree value
      expect(extractDisplayText(result.current.messages[0])).toBe("");
    });
  });

  describe("updateMessageId buffer migration", () => {
    it("should migrate buffer key when updateMessageId is called", () => {
      const { result } = renderHook(() => useChatState());
      const msg = createAssistantMessage(buildMessageId("temp-id"));

      act(() => {
        result.current.addMessage(msg);
        result.current.updateMessageContent(buildMessageId("temp-id"), "streamed content");
      });

      act(() => {
        result.current.updateMessageId(buildMessageId("temp-id"), buildMessageId("persisted-id"));
      });

      // messages should now reference persisted-id and still show the content
      const persisted = result.current.messages.find((m) => m.id === buildMessageId("persisted-id"));
      expect(persisted).toBeDefined();
      expect(persisted ? extractDisplayText(persisted) : undefined).toBe("streamed content");
    });
  });

  describe("branch isolation", () => {
    it("should not show buffer content for messages not on current branch", () => {
      const { result } = renderHook(() => useChatState());
      const user = createUserMessage("hello");
      const userId = assertId(user.id);
      const branchA = createAssistantMessage(buildMessageId("branch-a"), userId);
      const branchB = createAssistantMessage(buildMessageId("branch-b"), userId);

      act(() => {
        result.current.addMessage(user);
        result.current.addMessage(branchA);
      });

      // Switch to branchA and set a buffer
      act(() => {
        result.current.updateMessageContent(buildMessageId("branch-a"), "branch a content");
      });

      // Now add branchB and switch to it
      act(() => {
        result.current.addMessage(branchB);
        result.current.setActiveMessageId(buildMessageId("branch-b"));
      });

      // branch-a buffer should not appear in current branch messages
      const ids = result.current.messages.map((m) => m.id);
      expect(ids).not.toContain(buildMessageId("branch-a"));
    });

    it("should include non-active branch buffers in saveableMessages", () => {
      const { result } = renderHook(() => useChatState());
      const user = createUserMessage("hello");
      const userId = assertId(user.id);
      const branchA = createAssistantMessage(buildMessageId("branch-a"), userId);
      const branchB = createAssistantMessage(buildMessageId("branch-b"), userId);

      act(() => {
        result.current.addMessage(user);
        result.current.addMessage(branchA);
        result.current.updateMessageContent(buildMessageId("branch-a"), "branch a content");
        result.current.addMessage(branchB);
        result.current.setActiveMessageId(buildMessageId("branch-b"));
      });

      const saveableBranchA = result.current.saveableMessages.find(
        (message) => message.id === buildMessageId("branch-a"),
      );
      expect(saveableBranchA ? extractDisplayText(saveableBranchA) : undefined).toBe("branch a content");
    });
  });

  describe("setReasoningPartId", () => {
    it("should update reasoningPartId in buffer if message exists", () => {
      const { result } = renderHook(() => useChatState());
      const msg = createAssistantMessage(buildMessageId("assistant-1"));

      act(() => {
        result.current.addMessage(msg);
        result.current.initializeStreamBuffer(buildMessageId("assistant-1"), buildPartId("ans-1"), "");
      });

      act(() => {
        result.current.setReasoningPartId(buildMessageId("assistant-1"), buildPartId("reason-1"));
      });

      act(() => {
        result.current.finishStreaming(buildMessageId("assistant-1"), {
          generation_request: { model: "m" },
        });
      });

      const node = result.current.chatTree.nodeMap.get(buildMessageId("assistant-1"));
      expect(node).toBeDefined();
    });

    it("should do nothing if message does not exist in buffer", () => {
      const { result } = renderHook(() => useChatState());
      const treeBefore = result.current.chatTree;

      act(() => {
        result.current.setReasoningPartId(buildMessageId("non-existent"), buildPartId("reason-1"));
      });

      expect(result.current.chatTree).toBe(treeBefore);
    });
  });
});

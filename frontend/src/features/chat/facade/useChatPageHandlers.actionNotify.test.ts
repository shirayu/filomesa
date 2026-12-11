import { act, renderHook } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { buildMessageId } from "@/test/utils/semantic-type-builders";
import { trustedWireModelId } from "@/types/semantic-types.gen";
import {
  applyChatPageStateOverrides,
  type ChatPageStateOverrides,
  createChatPageStateFixture,
} from "./__tests__/chatPageStateFixture";
import { useChatPageHandlers } from "./useChatPageHandlers";

type ChatPageState = Parameters<typeof useChatPageHandlers>[0];

const createState = (overrides: ChatPageStateOverrides = {}): ChatPageState => {
  const state = createChatPageStateFixture();
  state.models.selectedModel = trustedWireModelId("model-1");
  return applyChatPageStateOverrides(state, overrides);
};

describe("useChatPageHandlers notify-required noop routing", () => {
  it("notifies the user when regenerate returns a notify-required noop instead of silently doing nothing", async () => {
    const state = createState({
      chat: {
        actions: {
          regenerateAssistantMessage: vi
            .fn()
            .mockResolvedValue({ status: "noop", notify: true, reason: "regenerate-target-not-assistant" }),
        },
      },
    });
    const { result } = renderHook(() => useChatPageHandlers(state));

    await act(async () => {
      await result.current.handleRegenerateMessage(buildMessageId("msg-1"));
    });

    expect(state.helpers.handleError).toHaveBeenCalledWith(expect.any(Error), "chat.failure.actionUnavailable");
    expect(state.session.saveStatusController.markSaved).not.toHaveBeenCalled();
    expect(state.session.saveStatusController.markUnsaved).not.toHaveBeenCalled();
  });

  it("does not notify the user when regenerate returns a non-notifying background noop", async () => {
    const state = createState({
      chat: {
        actions: {
          regenerateAssistantMessage: vi.fn().mockResolvedValue({ status: "noop", notify: false }),
        },
      },
    });
    const { result } = renderHook(() => useChatPageHandlers(state));

    await act(async () => {
      await result.current.handleRegenerateMessage(buildMessageId("msg-1"));
    });

    expect(state.helpers.handleError).not.toHaveBeenCalled();
    expect(state.session.saveStatusController.markSaved).not.toHaveBeenCalled();
    expect(state.session.saveStatusController.markUnsaved).not.toHaveBeenCalled();
  });
});

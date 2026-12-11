import { act, renderHook } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { createChatPageStateFixture } from "@/features/chat/facade/__tests__/chatPageStateFixture";
import { useChatPageHandlers } from "./useChatPageHandlers";

describe("useChatPageHandlers send preparation", () => {
  it("routes cancellation to preparation before handoff and Stop after handoff", () => {
    const state = createChatPageStateFixture();
    const cancelSendPreparation = vi.fn().mockReturnValueOnce(true).mockReturnValueOnce(false);
    const stopMessage = vi.fn();
    state.chat.actions.cancelSendPreparation = cancelSendPreparation;
    state.chat.actions.stopMessage = stopMessage;
    const { result } = renderHook(() => useChatPageHandlers(state));

    act(() => result.current.handleCancelSendPreparation());
    expect(cancelSendPreparation).toHaveBeenCalledOnce();
    expect(stopMessage).not.toHaveBeenCalled();

    act(() => result.current.handleCancelSendPreparation());
    expect(cancelSendPreparation).toHaveBeenCalledTimes(2);
    expect(stopMessage).toHaveBeenCalledOnce();
  });

  it("does not classify canceled preparation as success or failure", async () => {
    const state = createChatPageStateFixture();
    state.chat.actions.sendMessage = vi.fn().mockResolvedValue({
      admission: "admitted",
      status: "aborted",
      reason: "preparation-canceled",
    });
    const { result } = renderHook(() => useChatPageHandlers(state));

    await act(async () => result.current.handleSendMessage("hello"));

    expect(state.helpers.handleError).not.toHaveBeenCalled();
    expect(state.session.saveStatusController.markSaved).not.toHaveBeenCalled();
    expect(state.session.saveStatusController.markUnsaved).not.toHaveBeenCalled();
  });
});

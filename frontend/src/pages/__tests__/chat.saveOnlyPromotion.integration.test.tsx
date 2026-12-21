import { QueryClient } from "@tanstack/react-query";
import { act, renderHook } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { useChatComposerScope } from "@/features/chat/facade/useChatComposerScope";
import { useChatSessionSavedHandler } from "@/features/chat/facade/useChatSessionSavedHandler";
import { useReasoningEffortChatParams } from "@/features/chat/parameters/hooks/useReasoningEffortChatParams";
import { buildSessionId, buildUserId } from "@/test/utils/semantic-type-builders";
import { USER_SETTING_DEFAULTS } from "@/types/api/contracts.gen";
import type { SessionId } from "@/types/semantic-types.gen";
import { trustedSessionRevision } from "@/types/semantic-types.gen";

vi.mock("@/hooks/useUserSetting", () => ({
  useUserSetting: () => ({
    setting: { ...USER_SETTING_DEFAULTS, settings: { ...USER_SETTING_DEFAULTS.settings } },
  }),
}));

describe("save-only session promotion and composer scope", () => {
  it("keeps JSON Schema draft and effective response format for the promoted conversation", () => {
    const sessionId = buildSessionId("saved-only-session");
    const otherSessionId = buildSessionId("other-session");
    const queryClient = new QueryClient();
    const navigate = vi.fn();
    const setCurrentSessionId = vi.fn();
    const initialProps: { routeSessionId: SessionId | undefined } = { routeSessionId: undefined };
    const { result, rerender } = renderHook(
      ({ routeSessionId }: { routeSessionId: SessionId | undefined }) => {
        const composerScope = useChatComposerScope(routeSessionId, false);
        const params = useReasoningEffortChatParams([], null, composerScope.sessionScopeKey);
        const onSessionSaved = useChatSessionSavedHandler({
          currentSessionId: undefined,
          navigate,
          onSessionPromoted: composerScope.markSessionPromoted,
          queryClient,
          setCurrentSessionId,
        });
        return {
          composerScope,
          onSessionSaved,
          structuredOutput: params.structuredOutput,
          chatParams: params.chatParams,
        };
      },
      { initialProps },
    );

    act(() => {
      result.current.structuredOutput.setMode("json_schema");
      result.current.structuredOutput.setSchemaText('{"type":"object","properties":{"ok":{"type":"boolean"}}}');
    });
    const expectedSchema = result.current.structuredOutput.draft.schemaText;
    const expectedResponseFormat = result.current.chatParams.response_format;
    const session = {
      id: sessionId,
      user_id: buildUserId("user-1"),
      title: null,
      created_at: "2026-02-20T00:00:00Z",
      last_activity: "2026-02-20T00:00:00Z",
      revision: trustedSessionRevision(1),
    };

    act(() => result.current.onSessionSaved({ session, saved_message_count: 1, saved_messages: [] }));
    rerender({ routeSessionId: sessionId });

    expect(result.current.structuredOutput.draft.schemaText).toBe(expectedSchema);
    expect(result.current.chatParams.response_format).toEqual(expectedResponseFormat);
    expect(navigate).toHaveBeenCalledWith(expect.stringContaining(sessionId), { replace: false });

    rerender({ routeSessionId: otherSessionId });

    expect(result.current.structuredOutput.draft.mode).toBe("default");
    expect(result.current.chatParams).not.toHaveProperty("response_format");
  });
});

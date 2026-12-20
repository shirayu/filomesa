import { QueryClient } from "@tanstack/react-query";
import { act, renderHook } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import minimalWorkflowFixture from "@/features/chat/automation/__fixtures__/minimal_workflow.json";
import { normalizeWorkflowDefinition } from "@/features/chat/automation/usecases.validation";
import { useReasoningEffortChatParams } from "@/features/chat/parameters/hooks/useReasoningEffortChatParams";
import { CHAT_BOUNDARY_KEYS } from "@/features/chat/shared/chatBoundaryKey";
import { USER_SETTING_DEFAULTS } from "@/types/api/contracts.gen";
import { trustedWireModelId } from "@/types/semantic-types.gen";
import { resetChatSaveCoordinatorForTest } from "../sessions/chatSaveCoordinator";
import { useChatFacade } from "./useChatFacade";

vi.mock("react-i18next", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-i18next")>()),
  useTranslation: () => ({ t: (key: string) => key }),
}));

vi.mock("@/hooks/useUserSetting", () => ({
  useUserSetting: () => ({ setting: { ...USER_SETTING_DEFAULTS, reasoning_effort_default: null } }),
}));

vi.mock("@/features/chat/streaming/chatStream", () => ({
  createChatStream: vi.fn(),
  processStreamChunk: vi.fn(),
}));

vi.mock("@/features/chat/sessions/chatSessionService", () => ({
  chatSessionService: { getChatSessionMetadata: vi.fn().mockResolvedValue({ revision: 1 }), saveSession: vi.fn() },
}));

import { createChatStream, processStreamChunk } from "@/features/chat/streaming/chatStream";

const model = trustedWireModelId("gpt-3.5-turbo");
const queryClient = new QueryClient();

const renderComposerAndChat = (automationWorkflows?: Parameters<typeof useChatFacade>[0]["automationWorkflows"]) =>
  renderHook(() => {
    const composer = useReasoningEffortChatParams([], null, CHAT_BOUNDARY_KEYS.new);
    const chat = useChatFacade({
      selectedModel: model,
      chatParams: composer.chatParams,
      chatPromptConfig: null,
      onSessionGone: vi.fn(),
      queryClient,
      isTempMode: true,
      automationWorkflows,
    });
    return { composer, chat };
  });

const send = async (result: ReturnType<typeof renderComposerAndChat>["result"], text: string) => {
  vi.mocked(createChatStream).mockResolvedValue((async function* () {})());
  vi.mocked(processStreamChunk).mockReturnValue({ content: null });
  await act(async () => {
    await result.current.chat.sendMessage(text);
  });
  return {
    streamArgs: vi.mocked(createChatStream).mock.calls.at(-1)?.[0],
    recorded: result.current.chat.messages.find((message) => message.role === "assistant")?.generation_request
      ?.chat_params,
  };
};

describe("composer structured output through the send path", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    resetChatSaveCoordinatorForTest();
  });

  it("sends no response_format and records none when the composer stays on Default", async () => {
    const { result } = renderComposerAndChat();
    const { streamArgs, recorded } = await send(result, "plain");

    expect(streamArgs?.chatParams).not.toHaveProperty("response_format");
    expect(recorded).not.toHaveProperty("response_format");
  });

  it("carries the selected JSON Schema identically to the stream request and the generation record", async () => {
    const { result } = renderComposerAndChat();
    act(() => result.current.composer.structuredOutput.setMode("json_schema"));
    act(() => result.current.composer.structuredOutput.setSchemaText('{"type":"object"}'));
    const expected = { type: "json_schema", json_schema: { name: "response", schema: { type: "object" } } };

    const { streamArgs, recorded } = await send(result, "structured");

    expect(streamArgs?.chatParams.response_format).toEqual(expected);
    expect(recorded?.response_format).toEqual(expected);
  });

  it("lets a before_stream_start workflow patch override the composer value in request and record", async () => {
    const workflow = normalizeWorkflowDefinition({
      ...minimalWorkflowFixture,
      events: [
        {
          ...minimalWorkflowFixture.events[0],
          steps: [
            {
              type: "step.set.chat_params",
              id: "set-chat-params",
              params: { patch: { response_format: { type: "json_object" } } },
            },
          ],
        },
      ],
    });
    const { result } = renderComposerAndChat([workflow]);
    act(() => result.current.composer.structuredOutput.setMode("json_schema"));
    act(() => result.current.composer.structuredOutput.setSchemaText('{"type":"object"}'));

    const { streamArgs, recorded } = await send(result, "patched");

    expect(streamArgs?.chatParams.response_format).toEqual({ type: "json_object" });
    expect(recorded?.response_format).toEqual({ type: "json_object" });
  });
});

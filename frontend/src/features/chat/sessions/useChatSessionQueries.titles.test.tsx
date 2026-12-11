import { renderHook, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { CACHE_KEYS } from "@/constants/cache";
import { DEFAULT_SETTING } from "@/hooks/userSettingState";
import { useUserSetting } from "@/hooks/useUserSetting";
import { buildSessionId } from "@/test/utils/semantic-type-builders";
import type { ModelResponse } from "@/types/api/types.gen";
import type { Message } from "@/types/chat";
import { CLIENT_ERROR_CODE, ClientCodedError } from "@/types/errors";
import { trustedWireModelId } from "@/types/semantic-types.gen";
import { titleGenerationService } from "../services/titleGenerationService";
import { chatSessionService } from "./chatSessionService";
import {
  createHistoryResponse,
  createTestMessage,
  createTestQueryClient,
  createTestSession,
  createWrapper,
} from "./useChatSessionQueries.test-helpers";
import { useGenerateChatSessionTitle, useGenerateMultipleTitles } from "./useChatSessionTitleQueries";

const testModel = trustedWireModelId("gpt-4");
const dedicatedTitleModel = trustedWireModelId("title-only-model");
const { runWithModelLeaseMock, modelCatalog } = vi.hoisted(() => {
  const availableModels: ModelResponse[] = [];
  return {
    runWithModelLeaseMock: vi.fn((_model: unknown, operation: () => Promise<unknown>) => operation()),
    modelCatalog: { availableModels },
  };
});

vi.mock("./chatSessionService", () => ({
  chatSessionService: {
    listSessions: vi.fn(),
    deleteSession: vi.fn(),
    updateTitle: vi.fn(),
    getChatHistory: vi.fn(),
  },
}));

vi.mock("../services/titleGenerationService", () => ({
  titleGenerationService: {
    generateTitle: vi.fn(),
    generateMultipleTitles: vi.fn(),
  },
}));

vi.mock("@/hooks/useUserSetting", () => ({ useUserSetting: vi.fn() }));

vi.mock("@/hooks/resources/useModelControl", () => ({
  useModelControl: () => ({ runWithModelLease: runWithModelLeaseMock }),
}));

vi.mock("@/hooks/resources/useModels", () => ({
  useModels: () => ({ availableModels: modelCatalog.availableModels }),
}));

const setTitleSetting = (
  enabled: boolean,
  modelId: ReturnType<typeof trustedWireModelId> | null,
  contextMaxChars = 3000,
) => {
  vi.mocked(useUserSetting).mockReturnValue({
    setting: {
      ...DEFAULT_SETTING,
      settings: {
        ...DEFAULT_SETTING.settings,
        chat: {
          ...DEFAULT_SETTING.settings.chat,
          title_generation: {
            ...DEFAULT_SETTING.settings.chat.title_generation,
            auto_title_generation_prompt: "Generate a concise title",
            auto_multiple_title_generation_prompt: "Generate 3 title suggestions",
            auto_multiple_title_generation_max_tokens: 2000,
            title_generation_context_max_chars: contextMaxChars,
            title_generation_model_enabled: enabled,
            title_generation_model_id: modelId,
          },
        },
      },
    },
    syncSetting: () => {},
    reloadSetting: async () => {},
    enqueueChatModelViewPatch: () => {},
    isLoading: false,
  });
};

describe("useGenerateChatSessionTitle", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    modelCatalog.availableModels = [];
    setTitleSetting(false, null);
  });

  it("should generate title with provided messages", async () => {
    const messages: Message[] = [
      createTestMessage({ id: "msg-1", role: "user", text: "Hello", parent_chat_message_id: null }),
      createTestMessage({
        id: "msg-2",
        role: "assistant",
        text: "Hi",
        parent_chat_message_id: "msg-1",
      }),
    ];

    const generatedTitle = "Greeting Conversation";
    vi.mocked(titleGenerationService.generateTitle).mockResolvedValueOnce(generatedTitle);
    vi.mocked(chatSessionService.updateTitle).mockResolvedValueOnce({
      session: createTestSession({ id: buildSessionId("session-1"), title: generatedTitle }),
    });

    const { result } = renderHook(() => useGenerateChatSessionTitle(), { wrapper: createWrapper() });

    result.current.mutate({
      sessionId: buildSessionId("session-1"),
      conversationModel: testModel,
      model: testModel,
      messages,
    });

    await waitFor(() => {
      expect(result.current.isSuccess).toBe(true);
    });

    expect(titleGenerationService.generateTitle).toHaveBeenCalledWith(messages, "Generate a concise title", "gpt-4", {
      conversationModel: testModel,
      contextMaxChars: 3000,
    });
    expect(chatSessionService.updateTitle).toHaveBeenCalledWith(buildSessionId("session-1"), generatedTitle);
  });

  it("uses and leases the configured model for saved automatic title generation", async () => {
    setTitleSetting(true, dedicatedTitleModel, 1500);
    vi.mocked(titleGenerationService.generateTitle).mockResolvedValueOnce("Dedicated title");
    vi.mocked(chatSessionService.updateTitle).mockResolvedValueOnce({
      session: createTestSession({ id: buildSessionId("session-dedicated-title"), title: "Dedicated title" }),
    });
    const messages = [createTestMessage({ id: "msg-1", role: "user", text: "Hello", parent_chat_message_id: null })];
    const { result } = renderHook(() => useGenerateChatSessionTitle(), { wrapper: createWrapper() });

    result.current.mutate({
      sessionId: buildSessionId("session-dedicated-title"),
      conversationModel: testModel,
      model: testModel,
      messages,
    });

    await waitFor(() => expect(result.current.isSuccess).toBe(true));

    expect(titleGenerationService.generateTitle).toHaveBeenCalledWith(
      messages,
      "Generate a concise title",
      dedicatedTitleModel,
      { conversationModel: testModel, contextMaxChars: 1500 },
    );
    expect(runWithModelLeaseMock).toHaveBeenCalledWith(dedicatedTitleModel, expect.any(Function));
  });

  it("updates session metadata after generated title mutation settles", async () => {
    const queryClient = createTestQueryClient();
    const session = createTestSession({ id: buildSessionId("session-1"), title: "Old Title" });
    queryClient.setQueryData(CACHE_KEYS.CHAT_SESSION_META(session.id), session);
    const messages = [createTestMessage({ id: "msg-1", text: "Hello", parent_chat_message_id: null })];
    const generatedTitle = "Generated Title";

    vi.mocked(titleGenerationService.generateTitle).mockResolvedValueOnce(generatedTitle);
    vi.mocked(chatSessionService.updateTitle).mockResolvedValueOnce({
      session: { ...session, title: generatedTitle },
    });

    const { result } = renderHook(() => useGenerateChatSessionTitle(), { wrapper: createWrapper(queryClient) });

    result.current.mutate({ sessionId: session.id, conversationModel: testModel, model: testModel, messages });

    await waitFor(() => {
      expect(result.current.isSuccess).toBe(true);
    });

    expect(queryClient.getQueryData(CACHE_KEYS.CHAT_SESSION_META(session.id))).toMatchObject({
      title: generatedTitle,
    });
  });

  it("should fetch messages from session history when not provided", async () => {
    const messages = [
      createTestMessage({ id: "msg-1", role: "user", text: "Hello", parent_chat_message_id: null }),
      createTestMessage({
        id: "msg-2",
        role: "assistant",
        text: "Hi",
        parent_chat_message_id: "msg-1",
      }),
    ];
    const mockHistory = createHistoryResponse(messages);

    vi.mocked(chatSessionService.getChatHistory).mockResolvedValueOnce(mockHistory);
    vi.mocked(titleGenerationService.generateTitle).mockResolvedValueOnce("Generated Title");
    vi.mocked(chatSessionService.updateTitle).mockResolvedValueOnce({
      session: createTestSession({ id: buildSessionId("session-1"), title: "Generated Title" }),
    });

    const { result } = renderHook(() => useGenerateChatSessionTitle(), { wrapper: createWrapper() });

    result.current.mutate({ sessionId: buildSessionId("session-1"), conversationModel: testModel, model: testModel });

    await waitFor(() => {
      expect(result.current.isSuccess).toBe(true);
    });

    expect(chatSessionService.getChatHistory).toHaveBeenCalledWith(buildSessionId("session-1"));
  });

  it("should preserve reasoning parts from history messages when generating title", async () => {
    const messages = [
      createTestMessage({
        id: "msg-1",
        role: "assistant",
        parts: [
          { type: "text", text: "Answer" },
          { type: "reasoning", thinking: "Reasoning text" },
        ],
        parent_chat_message_id: null,
        generation_request: { model: "gpt-4" },
      }),
    ];
    const mockHistory = createHistoryResponse(messages);

    vi.mocked(chatSessionService.getChatHistory).mockResolvedValueOnce(mockHistory);
    vi.mocked(titleGenerationService.generateTitle).mockResolvedValueOnce("Generated Title");
    vi.mocked(chatSessionService.updateTitle).mockResolvedValueOnce({
      session: createTestSession({ id: buildSessionId("session-1"), title: "Generated Title" }),
    });

    const { result } = renderHook(() => useGenerateChatSessionTitle(), { wrapper: createWrapper() });

    result.current.mutate({ sessionId: buildSessionId("session-1"), conversationModel: testModel, model: testModel });

    await waitFor(() => {
      expect(result.current.isSuccess).toBe(true);
    });

    expect(titleGenerationService.generateTitle).toHaveBeenCalledWith(
      [
        expect.objectContaining({
          parts: [
            { type: "text", text: "Answer" },
            { type: "reasoning", thinking: "Reasoning text" },
          ],
        }),
      ],
      "Generate a concise title",
      testModel,
      { automationWorkflows: undefined, conversationModel: testModel, sourceMode: undefined, contextMaxChars: 3000 },
    );
  });

  it("should throw a messages-required client coded error when no messages found in session", async () => {
    vi.mocked(chatSessionService.getChatHistory).mockResolvedValueOnce(createHistoryResponse([]));

    const { result } = renderHook(() => useGenerateChatSessionTitle(), { wrapper: createWrapper() });

    result.current.mutate({ sessionId: buildSessionId("session-1"), conversationModel: testModel, model: testModel });

    await waitFor(() => {
      expect(result.current.isError).toBe(true);
    });

    expect(result.current.error).toBeInstanceOf(ClientCodedError);
    expect(result.current.error).toMatchObject({
      code: CLIENT_ERROR_CODE.TITLE_GENERATION_MESSAGES_REQUIRED,
      context: { historyMessageCount: 0 },
    });
  });

  it("should handle title generation errors", async () => {
    const messages: Message[] = [
      createTestMessage({ id: "msg-1", role: "user", text: "Hello", parent_chat_message_id: null }),
    ];
    const error = new Error("Generation failed");

    vi.mocked(titleGenerationService.generateTitle).mockRejectedValueOnce(error);

    const { result } = renderHook(() => useGenerateChatSessionTitle(), { wrapper: createWrapper() });

    result.current.mutate({
      sessionId: buildSessionId("session-1"),
      conversationModel: testModel,
      model: testModel,
      messages,
    });

    await waitFor(() => {
      expect(result.current.isError).toBe(true);
    });

    expect(result.current.error).toBe(error);
  });
});

describe("useGenerateMultipleTitles", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    modelCatalog.availableModels = [];
  });

  it("should generate multiple titles with provided messages", async () => {
    const messages: Message[] = [
      createTestMessage({ id: "msg-1", role: "user", text: "Hello", parent_chat_message_id: null }),
      createTestMessage({
        id: "msg-2",
        role: "assistant",
        text: "Hi",
        parent_chat_message_id: "msg-1",
      }),
    ];

    const generatedTitles = ["Title 1", "Title 2", "Title 3"];
    vi.mocked(titleGenerationService.generateMultipleTitles).mockResolvedValueOnce(generatedTitles);

    const { result } = renderHook(() => useGenerateMultipleTitles(), { wrapper: createWrapper() });

    result.current.mutate({ conversationModel: testModel, model: testModel, messages });

    await waitFor(() => {
      expect(result.current.isSuccess).toBe(true);
    });

    expect(result.current.data).toEqual(generatedTitles);
    expect(titleGenerationService.generateMultipleTitles).toHaveBeenCalledWith(
      messages,
      "Generate 3 title suggestions",
      "gpt-4",
      2000,
      { automationWorkflows: undefined, conversationModel: testModel, sourceMode: undefined, contextMaxChars: 3000 },
    );
  });

  it("uses and leases the configured model for manual title candidates", async () => {
    setTitleSetting(true, dedicatedTitleModel, 1500);
    vi.mocked(titleGenerationService.generateMultipleTitles).mockResolvedValueOnce(["Title"]);
    const messages = [createTestMessage({ id: "msg-1", role: "user", text: "Hello", parent_chat_message_id: null })];
    const { result } = renderHook(() => useGenerateMultipleTitles(), { wrapper: createWrapper() });

    result.current.mutate({ conversationModel: testModel, model: testModel, messages });

    await waitFor(() => expect(result.current.isSuccess).toBe(true));

    expect(titleGenerationService.generateMultipleTitles).toHaveBeenCalledWith(
      messages,
      "Generate 3 title suggestions",
      dedicatedTitleModel,
      2000,
      { automationWorkflows: undefined, conversationModel: testModel, sourceMode: undefined, contextMaxChars: 1500 },
    );
    expect(runWithModelLeaseMock).toHaveBeenCalledWith(dedicatedTitleModel, expect.any(Function));
  });

  it("should fetch messages from session history when not provided", async () => {
    const messages = [createTestMessage({ id: "msg-1", role: "user", text: "Hello", parent_chat_message_id: null })];
    const mockHistory = createHistoryResponse(messages);

    vi.mocked(chatSessionService.getChatHistory).mockResolvedValueOnce(mockHistory);
    vi.mocked(titleGenerationService.generateMultipleTitles).mockResolvedValueOnce(["Title 1", "Title 2"]);

    const { result } = renderHook(() => useGenerateMultipleTitles(), { wrapper: createWrapper() });

    result.current.mutate({ conversationModel: testModel, model: testModel, sessionId: buildSessionId("session-1") });

    await waitFor(() => {
      expect(result.current.isSuccess).toBe(true);
    });

    expect(chatSessionService.getChatHistory).toHaveBeenCalledWith(buildSessionId("session-1"));
  });

  it("should throw a messages-required client coded error when no messages provided and no sessionId", async () => {
    const { result } = renderHook(() => useGenerateMultipleTitles(), { wrapper: createWrapper() });

    result.current.mutate({ conversationModel: testModel, model: testModel });

    await waitFor(() => {
      expect(result.current.isError).toBe(true);
    });

    expect(result.current.error).toBeInstanceOf(ClientCodedError);
    expect(result.current.error).toMatchObject({
      code: CLIENT_ERROR_CODE.TITLE_GENERATION_MESSAGES_REQUIRED,
      context: { messageCount: 0 },
    });
  });

  it("should throw a messages-required client coded error when no messages found in session", async () => {
    vi.mocked(chatSessionService.getChatHistory).mockResolvedValueOnce(createHistoryResponse([]));

    const { result } = renderHook(() => useGenerateMultipleTitles(), { wrapper: createWrapper() });

    result.current.mutate({ conversationModel: testModel, model: testModel, sessionId: buildSessionId("session-1") });

    await waitFor(() => {
      expect(result.current.isError).toBe(true);
    });

    expect(result.current.error).toBeInstanceOf(ClientCodedError);
    expect(result.current.error).toMatchObject({
      code: CLIENT_ERROR_CODE.TITLE_GENERATION_MESSAGES_REQUIRED,
      context: { historyMessageCount: 0 },
    });
  });

  it("should handle generation errors", async () => {
    const messages: Message[] = [
      createTestMessage({ id: "msg-1", role: "user", text: "Hello", parent_chat_message_id: null }),
    ];
    const error = new Error("Generation failed");

    vi.mocked(titleGenerationService.generateMultipleTitles).mockRejectedValueOnce(error);

    const { result } = renderHook(() => useGenerateMultipleTitles(), { wrapper: createWrapper() });

    result.current.mutate({ conversationModel: testModel, model: testModel, messages });

    await waitFor(() => {
      expect(result.current.isError).toBe(true);
    });

    expect(result.current.error).toBe(error);
  });
});

import { describe, expect, it } from "vitest";
import { buildMessageId, buildTokenCount, buildWireModelId } from "@/test/utils/semantic-type-builders";
import type { Message } from "@/types/chat";
import { deriveContextUsageDisplay, getUsageColor } from "./contextUsage";

const selectedModel = buildWireModelId("gpt-4o-mini");
const siblingModel = buildWireModelId("gpt-4o");

const baseMessage = (overrides: Partial<Message>): Message => ({
  id: buildMessageId("fixture-message"),
  role: "assistant",
  parts: [],
  session_id: null,
  user_id: null,
  parent_chat_message_id: null,
  created_at: "2026-08-16T00:00:00.000Z",
  ...overrides,
});

const completedAssistant = (overrides: Partial<Message> = {}): Message =>
  baseMessage({
    generation_request: { model: selectedModel },
    generation_result: {
      finish_reason: "stop",
      token_usage: { total_tokens: buildTokenCount(4000), prompt_tokens: buildTokenCount(3000) },
    },
    ...overrides,
  });

const userMessage = (): Message => baseMessage({ role: "user" });

describe("deriveContextUsageDisplay", () => {
  it("returns known usage/percentage when the last assistant message matches the model and window is known", () => {
    const result = deriveContextUsageDisplay({
      activeBranchMessages: [userMessage(), completedAssistant()],
      selectedModel,
      currentModel: {
        context_window_tokens: buildTokenCount(8000),
        context_window_source: "provider_reported",
      },
    });

    expect(result).toEqual({
      status: "known",
      usedTokens: 4000,
      windowTokens: 8000,
      percentage: 50,
      sourceKey: "provider_reported",
    });
  });

  it("clamps text percentage to one decimal without hiding overshoot beyond 100%", () => {
    const result = deriveContextUsageDisplay({
      activeBranchMessages: [
        completedAssistant({
          generation_result: {
            finish_reason: "stop",
            token_usage: { total_tokens: buildTokenCount(12345), prompt_tokens: buildTokenCount(12000) },
          },
        }),
      ],
      selectedModel,
      currentModel: { context_window_tokens: buildTokenCount(8000), context_window_source: "configured" },
    });

    expect(result).toEqual({
      status: "known",
      usedTokens: 12345,
      windowTokens: 8000,
      percentage: 154.3,
      sourceKey: "configured",
    });
  });

  it("returns window-only when window is known but usage is missing on the last assistant message", () => {
    const result = deriveContextUsageDisplay({
      activeBranchMessages: [completedAssistant({ generation_result: { finish_reason: "stop" } })],
      selectedModel,
      currentModel: { context_window_tokens: buildTokenCount(8000), context_window_source: "provider_reported" },
    });

    expect(result).toEqual({
      status: "window-only",
      windowTokens: 8000,
      sourceKey: "provider_reported",
      reasonKey: "usageUnavailable",
    });
  });

  it("returns window-only with usage unavailable when there is no assistant message on the branch yet", () => {
    const result = deriveContextUsageDisplay({
      activeBranchMessages: [userMessage()],
      selectedModel,
      currentModel: { context_window_tokens: buildTokenCount(8000), context_window_source: "provider_reported" },
    });

    expect(result).toEqual({
      status: "window-only",
      windowTokens: 8000,
      sourceKey: "provider_reported",
      reasonKey: "usageUnavailable",
    });
  });

  it("returns unknown when there is no assistant message and the window itself is unknown", () => {
    const result = deriveContextUsageDisplay({
      activeBranchMessages: [userMessage()],
      selectedModel,
      currentModel: {},
    });

    expect(result).toEqual({ status: "unknown", reasonKey: "windowUnknown" });
  });

  it("falls back to the previous completed generation's total_tokens as a lower bound when the last assistant message is streaming", () => {
    const result = deriveContextUsageDisplay({
      activeBranchMessages: [completedAssistant(), baseMessage({ isStreaming: true })],
      selectedModel,
      currentModel: { context_window_tokens: buildTokenCount(8000), context_window_source: "provider_reported" },
    });

    expect(result).toEqual({
      status: "known-streaming",
      usedTokens: 4000,
      windowTokens: 8000,
      percentage: 50,
      sourceKey: "provider_reported",
    });
  });

  it("does not fall back to an earlier generation when the last assistant message was aborted", () => {
    const result = deriveContextUsageDisplay({
      activeBranchMessages: [
        completedAssistant(),
        baseMessage({
          generation_request: { model: selectedModel },
          generation_result: { finish_reason: "aborted" },
        }),
      ],
      selectedModel,
      currentModel: { context_window_tokens: buildTokenCount(8000), context_window_source: "provider_reported" },
    });

    expect(result).toEqual({
      status: "window-only",
      windowTokens: 8000,
      sourceKey: "provider_reported",
      reasonKey: "usageUnavailable",
    });
  });
  it("does not fall back to an earlier generation when the last assistant message failed", () => {
    const result = deriveContextUsageDisplay({
      activeBranchMessages: [
        completedAssistant(),
        baseMessage({
          generation_request: { model: selectedModel },
          generation_result: {
            failure: { source: "server_observed" },
            token_usage: { total_tokens: buildTokenCount(4000) },
          },
        }),
      ],
      selectedModel,
      currentModel: { context_window_tokens: buildTokenCount(8000), context_window_source: "provider_reported" },
    });

    expect(result).toEqual({
      status: "window-only",
      windowTokens: 8000,
      sourceKey: "provider_reported",
      reasonKey: "usageUnavailable",
    });
  });

  it("does not use a sibling-branch or different-model last generation", () => {
    const result = deriveContextUsageDisplay({
      activeBranchMessages: [
        completedAssistant({ generation_request: { model: siblingModel } }),
        userMessage(),
        baseMessage({
          generation_request: { model: siblingModel },
          generation_result: { finish_reason: "stop", token_usage: { total_tokens: buildTokenCount(999) } },
        }),
      ],
      selectedModel,
      currentModel: { context_window_tokens: buildTokenCount(8000), context_window_source: "provider_reported" },
    });

    expect(result).toEqual({
      status: "window-only",
      windowTokens: 8000,
      sourceKey: "provider_reported",
      reasonKey: "usageUnavailable",
    });
  });

  it("does not resurrect an earlier completed generation while a fresh assistant message is streaming", () => {
    const result = deriveContextUsageDisplay({
      activeBranchMessages: [userMessage(), baseMessage({ isStreaming: true })],
      selectedModel,
      currentModel: { context_window_tokens: buildTokenCount(8000), context_window_source: "provider_reported" },
    });

    expect(result).toEqual({
      status: "window-only",
      windowTokens: 8000,
      sourceKey: "provider_reported",
      reasonKey: "usageUnavailable",
    });
  });

  it("uses the previous completed assistant message's total_tokens as a lower bound while the last message is streaming", () => {
    const result = deriveContextUsageDisplay({
      activeBranchMessages: [userMessage(), completedAssistant(), userMessage(), baseMessage({ isStreaming: true })],
      selectedModel,
      currentModel: { context_window_tokens: buildTokenCount(8000), context_window_source: "provider_reported" },
    });

    expect(result).toEqual({
      status: "known-streaming",
      usedTokens: 4000,
      windowTokens: 8000,
      percentage: 50,
      sourceKey: "provider_reported",
    });
  });

  it("uses the previous completed assistant message's total_tokens as a lower bound right after the user submits, before the streaming placeholder is added", () => {
    const result = deriveContextUsageDisplay({
      activeBranchMessages: [completedAssistant(), userMessage()],
      selectedModel,
      currentModel: { context_window_tokens: buildTokenCount(8000), context_window_source: "provider_reported" },
      isGenerationPending: true,
    });

    expect(result).toEqual({
      status: "known-streaming",
      usedTokens: 4000,
      windowTokens: 8000,
      percentage: 50,
      sourceKey: "provider_reported",
    });
  });

  it("does not reuse the previous generation for a user message when no response generation is pending", () => {
    const result = deriveContextUsageDisplay({
      activeBranchMessages: [completedAssistant(), userMessage()],
      selectedModel,
      currentModel: { context_window_tokens: buildTokenCount(8000), context_window_source: "provider_reported" },
    });

    expect(result).toEqual({
      status: "window-only",
      windowTokens: 8000,
      sourceKey: "provider_reported",
      reasonKey: "usageUnavailable",
    });
  });

  it("falls back to window-only during streaming when there is no previous completed assistant message", () => {
    const result = deriveContextUsageDisplay({
      activeBranchMessages: [userMessage(), baseMessage({ isStreaming: true })],
      selectedModel,
      currentModel: { context_window_tokens: buildTokenCount(8000), context_window_source: "provider_reported" },
    });

    expect(result).toEqual({
      status: "window-only",
      windowTokens: 8000,
      sourceKey: "provider_reported",
      reasonKey: "usageUnavailable",
    });
  });

  it("does not use a previous message from a different model as the streaming lower bound", () => {
    const result = deriveContextUsageDisplay({
      activeBranchMessages: [
        completedAssistant({ generation_request: { model: siblingModel } }),
        userMessage(),
        baseMessage({ isStreaming: true }),
      ],
      selectedModel,
      currentModel: { context_window_tokens: buildTokenCount(8000), context_window_source: "provider_reported" },
    });

    expect(result).toEqual({
      status: "window-only",
      windowTokens: 8000,
      sourceKey: "provider_reported",
      reasonKey: "usageUnavailable",
    });
  });

  it("does not use an aborted previous message as the streaming lower bound", () => {
    const result = deriveContextUsageDisplay({
      activeBranchMessages: [
        baseMessage({
          generation_request: { model: selectedModel },
          generation_result: { finish_reason: "aborted" },
        }),
        userMessage(),
        baseMessage({ isStreaming: true }),
      ],
      selectedModel,
      currentModel: { context_window_tokens: buildTokenCount(8000), context_window_source: "provider_reported" },
    });

    expect(result).toEqual({
      status: "window-only",
      windowTokens: 8000,
      sourceKey: "provider_reported",
      reasonKey: "usageUnavailable",
    });
  });

  it("returns input-limit-only using prompt_tokens when only the LiteLLM input limit is known", () => {
    const result = deriveContextUsageDisplay({
      activeBranchMessages: [completedAssistant()],
      selectedModel,
      currentModel: { input_limit_tokens: buildTokenCount(6000), input_limit_source: "litellm_catalog" },
    });

    expect(result).toEqual({
      status: "input-limit-only",
      usedTokens: 3000,
      limitTokens: 6000,
      percentage: 50,
      sourceKey: "litellm_catalog",
    });
  });

  it("returns unknown when neither context window nor input limit is known", () => {
    const result = deriveContextUsageDisplay({
      activeBranchMessages: [completedAssistant()],
      selectedModel,
      currentModel: {},
    });

    expect(result).toEqual({ status: "unknown", reasonKey: "windowUnknown" });
  });

  it("returns unknown when the model itself is not resolved", () => {
    const result = deriveContextUsageDisplay({
      activeBranchMessages: [completedAssistant()],
      selectedModel,
      currentModel: undefined,
    });

    expect(result).toEqual({ status: "unknown", reasonKey: "windowUnknown" });
  });
});

describe("getUsageColor", () => {
  it("stays pure success color at and below the 70% plateau", () => {
    expect(getUsageColor(0)).toBe("var(--success-foreground)");
    expect(getUsageColor(70)).toBe("var(--success-foreground)");
  });

  it("blends success into warning between 70% and 90%", () => {
    expect(getUsageColor(80)).toBe("color-mix(in hsl, var(--warning-foreground) 50%, var(--success-foreground))");
  });

  it("blends warning into destructive between 90% and 100%", () => {
    expect(getUsageColor(95)).toBe("color-mix(in hsl, var(--destructive) 50%, var(--warning-foreground))");
  });

  it("stays pure destructive color at and beyond 100%", () => {
    expect(getUsageColor(100)).toBe("var(--destructive)");
    expect(getUsageColor(154.3)).toBe("var(--destructive)");
  });

  it("clamps negative percentages to the success floor", () => {
    expect(getUsageColor(-5)).toBe("var(--success-foreground)");
  });
});

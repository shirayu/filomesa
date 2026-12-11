import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { buildMessageId } from "@/test/utils/semantic-type-builders";
import type { Message } from "@/types/chat";
import { trustedDurationMilliseconds, trustedTokenCount } from "@/types/semantic-types.gen";
import { StreamingProgressIndicator } from "./StreamingProgressIndicator";

vi.mock("react-i18next", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-i18next")>()),
  useTranslation: () => ({
    t: (key: string, params?: Record<string, unknown>) => (params ? `${key}:${JSON.stringify(params)}` : key),
  }),
}));

// Stub useStreamingProgressMetrics so we control its output without timers
vi.mock("./streamingProgress/useStreamingProgressMetrics", () => ({
  useStreamingProgressMetrics: vi.fn(),
}));

import { useStreamingProgressMetrics } from "./streamingProgress/useStreamingProgressMetrics";

const mockMetrics = vi.mocked(useStreamingProgressMetrics);

const makeMessage = (overrides: Partial<Message> = {}): Message => ({
  id: buildMessageId("msg-1"),
  role: "assistant",
  parts: [{ type: "text", text: "" }],
  isStreaming: false,
  session_id: null,
  user_id: null,
  parent_chat_message_id: null,
  created_at: "2024-01-01T00:00:00Z",
  ...overrides,
});

const visibleMetrics = {
  isVisible: true,
  hasFirstToken: true,
  ttftMs: trustedDurationMilliseconds(300),
  reasoningElapsedMs: null,
  phaseElapsedMs: trustedDurationMilliseconds(1500),
  formattedSpeed: "12.3",
  isReasoningCompleted: false,
};

describe("StreamingProgressIndicator", () => {
  // --- streaming visible ---

  it("renders streaming badge when isStreaming=true and metrics.isVisible=true", () => {
    mockMetrics.mockReturnValue(visibleMetrics);

    render(
      <StreamingProgressIndicator
        content="hello"
        reasoningText=""
        isStreaming={true}
        message={makeMessage({ isStreaming: true })}
        showAfterCompletion={false}
      />,
    );

    expect(screen.getByText("chat.generation.generating")).toBeInTheDocument();
  });

  it("shows 'modelLoading' badge when hasFirstToken is false", () => {
    mockMetrics.mockReturnValue({ ...visibleMetrics, hasFirstToken: false, ttftMs: null });

    render(
      <StreamingProgressIndicator
        content=""
        reasoningText=""
        isStreaming={true}
        message={makeMessage({ isStreaming: true })}
        showAfterCompletion={false}
      />,
    );

    expect(screen.getByText("chat.generation.modelLoading")).toBeInTheDocument();
  });

  it("renders nothing when isStreaming=true but metrics.isVisible=false", () => {
    mockMetrics.mockReturnValue({ ...visibleMetrics, isVisible: false });

    const { container } = render(
      <StreamingProgressIndicator
        content=""
        reasoningText=""
        isStreaming={true}
        message={makeMessage({ isStreaming: true })}
        showAfterCompletion={false}
      />,
    );

    expect(container).toBeEmptyDOMElement();
  });

  // --- completed metrics ---

  it("renders completed badge when showAfterCompletion=true and message has metadata", () => {
    mockMetrics.mockReturnValue({ ...visibleMetrics, isVisible: false });

    const message = makeMessage({
      isStreaming: false,
      generation_telemetry: {
        started_at: "2024-01-01T00:00:00.000Z",
        completed_at: "2024-01-01T00:00:02.000Z",
        time_to_first_token_ms: trustedDurationMilliseconds(250),
      },
      generation_result: {
        token_usage: { completion_tokens: trustedTokenCount(40) },
      },
    });

    render(
      <StreamingProgressIndicator
        content="result"
        reasoningText=""
        isStreaming={false}
        message={message}
        showAfterCompletion={true}
      />,
    );

    expect(screen.getByText("chat.generation.completed")).toBeInTheDocument();
  });

  it("renders nothing when showAfterCompletion=false even if metadata exists", () => {
    mockMetrics.mockReturnValue({ ...visibleMetrics, isVisible: false });

    const message = makeMessage({
      isStreaming: false,
      generation_telemetry: {
        started_at: "2024-01-01T00:00:00.000Z",
        completed_at: "2024-01-01T00:00:02.000Z",
        time_to_first_token_ms: trustedDurationMilliseconds(250),
      },
    });

    const { container } = render(
      <StreamingProgressIndicator
        content="result"
        reasoningText=""
        isStreaming={false}
        message={message}
        showAfterCompletion={false}
      />,
    );

    expect(container).toBeEmptyDOMElement();
  });

  it("renders nothing when message has no relevant metadata", () => {
    mockMetrics.mockReturnValue({ ...visibleMetrics, isVisible: false });

    const { container } = render(
      <StreamingProgressIndicator
        content="result"
        reasoningText=""
        isStreaming={false}
        message={makeMessage()}
        showAfterCompletion={true}
      />,
    );

    expect(container).toBeEmptyDOMElement();
  });

  // --- completed metrics field display ---

  it("shows ttft badge with formatted time when ttftMs is set", () => {
    mockMetrics.mockReturnValue({ ...visibleMetrics, isVisible: false });

    const message = makeMessage({
      generation_telemetry: {
        time_to_first_token_ms: trustedDurationMilliseconds(400),
        started_at: "2024-01-01T00:00:00.000Z",
        completed_at: "2024-01-01T00:00:03.000Z",
      },
    });

    render(
      <StreamingProgressIndicator
        content="done"
        reasoningText=""
        isStreaming={false}
        message={message}
        showAfterCompletion={true}
      />,
    );

    // ttft badge rendered (key with time param)
    expect(screen.getByText(/chat.generation.ttft/)).toBeInTheDocument();
  });

  it("shows reasoning elapsed badge with '--:--' when reasoningElapsedMs is null", () => {
    mockMetrics.mockReturnValue({ ...visibleMetrics, isVisible: false });

    const message = makeMessage({
      generation_telemetry: {
        time_to_first_token_ms: trustedDurationMilliseconds(100),
        started_at: "2024-01-01T00:00:00.000Z",
        completed_at: "2024-01-01T00:00:01.000Z",
      },
    });

    render(
      <StreamingProgressIndicator
        content="done"
        reasoningText=""
        isStreaming={false}
        message={message}
        showAfterCompletion={true}
      />,
    );

    // reasoning badge has --:-- when no reasoning data
    expect(screen.getByText(/--:--/)).toBeInTheDocument();
  });

  it("shows speed '--' when completedDuration is zero or missing tokens", () => {
    mockMetrics.mockReturnValue({ ...visibleMetrics, isVisible: false });

    const message = makeMessage({
      generation_telemetry: {
        // no completion_tokens → speed is "--"
        time_to_first_token_ms: trustedDurationMilliseconds(100),
        started_at: "2024-01-01T00:00:00.000Z",
        completed_at: "2024-01-01T00:00:01.000Z",
      },
    });

    render(
      <StreamingProgressIndicator
        content="done"
        reasoningText=""
        isStreaming={false}
        message={message}
        showAfterCompletion={true}
      />,
    );

    expect(screen.getByText(/chat.generation.speed.*--/)).toBeInTheDocument();
  });
});

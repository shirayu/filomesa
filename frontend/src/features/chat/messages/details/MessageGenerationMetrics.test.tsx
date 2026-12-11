import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { buildMessageId, buildPartId, buildSessionId, buildUserId } from "@/test/utils/semantic-type-builders";
import type { Message } from "@/types/chat";
import { MessageGenerationMetrics } from "./MessageGenerationMetrics";

vi.mock("react-i18next", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-i18next")>()),
  useTranslation: () => ({ t: (key: string) => key }),
}));

vi.mock("@/lib/datetime", () => ({
  useDateTime: () => ({
    formatDisplay: (value: string) => `formatted:${value}`,
  }),
}));

const baseMessage = (): Message => ({
  id: buildMessageId("msg-1"),
  role: "assistant",
  parts: [],
  session_id: buildSessionId("session-1"),
  user_id: buildUserId("user-1"),
  parent_chat_message_id: null,
  created_at: "2026-01-01T00:00:00.000Z",
  isStreaming: false,
});

describe("MessageGenerationMetrics — Parts group", () => {
  it("does not render Parts group when part_telemetry is absent", () => {
    const message: Message = {
      ...baseMessage(),
      generation_telemetry: {
        started_at: "2026-01-01T00:00:00.000Z",
        completed_at: "2026-01-01T00:00:02.000Z",
      },
    };
    render(<MessageGenerationMetrics message={message} />);
    expect(screen.queryByText("chat.messageDetails.groupParts")).not.toBeInTheDocument();
  });

  it("does not render Parts group when part_telemetry is empty", () => {
    const message: Message = {
      ...baseMessage(),
      generation_telemetry: {
        started_at: "2026-01-01T00:00:00.000Z",
        completed_at: "2026-01-01T00:00:02.000Z",
        part_telemetry: {},
      },
    };
    render(<MessageGenerationMetrics message={message} />);
    expect(screen.queryByText("chat.messageDetails.groupParts")).not.toBeInTheDocument();
  });

  it("renders Parts group when reasoning + answer telemetry are present", () => {
    const answerPartId = buildPartId("00000000-0000-4000-8000-000000000101");
    const reasoningPartId = buildPartId("00000000-0000-4000-8000-000000000102");
    const message: Message = {
      ...baseMessage(),
      parts: [
        { type: "reasoning", thinking: "step", id: reasoningPartId },
        { type: "text", text: "answer", id: answerPartId },
      ],
      generation_telemetry: {
        started_at: "2026-01-01T00:00:00.000Z",
        completed_at: "2026-01-01T00:00:05.000Z",
        part_telemetry: {
          [reasoningPartId]: {
            source: "reasoning",
            generated_started_at: "2026-01-01T00:00:00.000Z",
            generated_completed_at: "2026-01-01T00:00:02.000Z",
          },
          [answerPartId]: {
            source: "answer",
            generated_started_at: "2026-01-01T00:00:02.000Z",
            generated_completed_at: "2026-01-01T00:00:05.000Z",
          },
        },
      },
    };
    render(<MessageGenerationMetrics message={message} />);

    expect(screen.getByText("chat.messageDetails.groupParts")).toBeInTheDocument();
    // Answer: 3000ms → 3.00s
    expect(screen.getByText("3.00s")).toBeInTheDocument();
    // Reasoning: 2000ms → 2.00s
    expect(screen.getByText("2.00s")).toBeInTheDocument();
  });

  it("renders summed reasoning duration for multiple reasoning parts", () => {
    const r1 = buildPartId("00000000-0000-4000-8000-000000000103");
    const r2 = buildPartId("00000000-0000-4000-8000-000000000104");
    const message: Message = {
      ...baseMessage(),
      parts: [
        { type: "reasoning", thinking: "step1", id: r1 },
        { type: "reasoning", thinking: "step2", id: r2 },
      ],
      generation_telemetry: {
        part_telemetry: {
          [r1]: {
            source: "reasoning",
            generated_started_at: "2026-01-01T00:00:00.000Z",
            generated_completed_at: "2026-01-01T00:00:01.000Z",
          },
          [r2]: {
            source: "reasoning",
            generated_started_at: "2026-01-01T00:00:01.000Z",
            generated_completed_at: "2026-01-01T00:00:03.500Z",
          },
        },
      },
    };
    render(<MessageGenerationMetrics message={message} />);

    // Total reasoning: 1000 + 2500 = 3500ms → 3.50s
    expect(screen.getByText("3.50s")).toBeInTheDocument();
  });

  it("does not render answer group or transition when reasoning-only", () => {
    const reasoningPartId = buildPartId("00000000-0000-4000-8000-000000000105");
    const message: Message = {
      ...baseMessage(),
      parts: [{ type: "reasoning", thinking: "only reasoning", id: reasoningPartId }],
      generation_telemetry: {
        part_telemetry: {
          [reasoningPartId]: {
            source: "reasoning",
            generated_started_at: "2026-01-01T00:00:00.000Z",
            generated_completed_at: "2026-01-01T00:00:02.000Z",
          },
        },
        transition_telemetry: [],
      },
    };
    render(<MessageGenerationMetrics message={message} />);

    expect(screen.getByText("chat.messageDetails.groupParts")).toBeInTheDocument();
    expect(screen.queryByText("chat.messageDetails.answerGenerationTime")).not.toBeInTheDocument();
    expect(screen.queryByText("chat.messageDetails.reasoningToAnswerSwitchTime")).not.toBeInTheDocument();
    expect(screen.getByText("2.00s")).toBeInTheDocument();
  });

  it("renders transition time when transition_telemetry has reasoning_to_answer entry", () => {
    const answerPartId = buildPartId("00000000-0000-4000-8000-000000000106");
    const reasoningPartId = buildPartId("00000000-0000-4000-8000-000000000107");
    const switchAt = "2026-01-01T00:00:02.000Z";
    const message: Message = {
      ...baseMessage(),
      parts: [
        { type: "reasoning", thinking: "r", id: reasoningPartId },
        { type: "text", text: "a", id: answerPartId },
      ],
      generation_telemetry: {
        part_telemetry: {
          [reasoningPartId]: {
            source: "reasoning",
            generated_started_at: "2026-01-01T00:00:00.000Z",
            generated_completed_at: "2026-01-01T00:00:02.000Z",
          },
          [answerPartId]: {
            source: "answer",
            generated_started_at: "2026-01-01T00:00:02.000Z",
            generated_completed_at: "2026-01-01T00:00:04.000Z",
          },
        },
        transition_telemetry: [{ kind: "reasoning_to_answer", at: switchAt }],
      },
    };
    render(<MessageGenerationMetrics message={message} />);

    expect(screen.getByText("chat.messageDetails.reasoningToAnswerSwitchTime:")).toBeInTheDocument();
    expect(screen.getByText(`formatted:${switchAt}`)).toBeInTheDocument();
  });
});

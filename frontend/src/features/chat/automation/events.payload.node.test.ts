import { describe, expect, it } from "vitest";
import { parsePartId, trustedDurationMilliseconds } from "@/types/semantic-types.gen";
import { buildStreamFinishedTelemetry, type StreamFinishedTelemetryInput } from "./events.payload";

const validPartId = parsePartId("11111111-1111-4111-8111-111111111111");

describe("automation event payload helpers", () => {
  it("omits stream_finished telemetry for error status", () => {
    const telemetry = {
      started_at: "2026-01-01T00:00:00.000Z",
      completed_at: "2026-01-01T00:00:01.000Z",
    } satisfies StreamFinishedTelemetryInput;

    expect(buildStreamFinishedTelemetry(telemetry, "error")).toBeNull();
  });

  it("normalizes invalid part ids, missing durations, and undefined token usage", () => {
    const telemetry = {
      started_at: "2026-01-01T00:00:00.000Z",
      completed_at: "2026-01-01T00:00:01.250Z",
      time_to_first_token_ms: trustedDurationMilliseconds(40),
      part_telemetry: {
        [validPartId]: {
          source: "answer",
          generated_started_at: "2026-01-01T00:00:00.100Z",
        },
      },
      transition_telemetry: [
        {
          // intentionally invalid: parseTelemetryPartId must normalize it to null
          from_part_id: "not-a-part-id",
          to_part_id: validPartId,
          kind: "reasoning_to_answer",
        },
      ],
    } satisfies StreamFinishedTelemetryInput;

    expect(buildStreamFinishedTelemetry(telemetry, "finished")).toEqual({
      generation: {
        time_to_first_token_ms: trustedDurationMilliseconds(40),
        generation_duration_ms: 1250,
        tokens_used: null,
      },
      parts: {
        [validPartId]: {
          generated_duration_ms: null,
          source: "answer",
        },
      },
      transitions: [
        {
          from_part_id: null,
          to_part_id: validPartId,
          kind: "reasoning_to_answer",
          at: null,
        },
      ],
    });
  });

  it("keeps valid telemetry part ids and omits invalid keys", () => {
    const telemetry = {
      part_telemetry: {
        [validPartId]: {
          source: "answer",
          generated_started_at: "2026-01-01T00:00:00.000Z",
          generated_completed_at: "2026-01-01T00:00:00.125Z",
        },
        "not-a-part-id": {
          source: "invalid",
          generated_started_at: "2026-01-01T00:00:00.000Z",
          generated_completed_at: "2026-01-01T00:00:00.250Z",
        },
      },
    } satisfies StreamFinishedTelemetryInput;

    expect(buildStreamFinishedTelemetry(telemetry, "finished")?.parts).toEqual({
      "11111111-1111-4111-8111-111111111111": {
        generated_duration_ms: 125,
        source: "answer",
      },
    });
  });

  it("returns an empty parts map when every telemetry part id is invalid", () => {
    const telemetry = {
      part_telemetry: {
        "not-a-part-id": {
          source: "invalid",
          generated_started_at: "2026-01-01T00:00:00.000Z",
          generated_completed_at: "2026-01-01T00:00:00.250Z",
        },
      },
    } satisfies StreamFinishedTelemetryInput;

    expect(buildStreamFinishedTelemetry(telemetry, "finished")?.parts).toEqual({});
  });
});

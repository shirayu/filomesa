import { extractDisplayText } from "@/features/chat/messages/components/messageItemUtils";
import type { GenerationTelemetryOutput } from "@/types/api/types.gen";
import type { Message } from "@/types/chat";
import {
  type DurationMilliseconds,
  type PartId,
  parseDurationMilliseconds,
  parsePartId,
} from "@/types/semantic-types.gen";
import type { STREAM_FINISHED_STATUS } from "@/types/workflow/contracts.gen";
import type { JsonObject, JsonValue, UserMessageSubmittedTriggerEvent } from "./types";

type StreamFinishedStatus = (typeof STREAM_FINISHED_STATUS)[keyof typeof STREAM_FINISHED_STATUS];

type SubmittedMessageParts = UserMessageSubmittedTriggerEvent["event"]["message"]["parts"];

type GenerationTelemetryTransition = NonNullable<GenerationTelemetryOutput["transition_telemetry"]>[number];

export type StreamFinishedTelemetryInput = Omit<GenerationTelemetryOutput, "transition_telemetry"> & {
  transition_telemetry?: Array<
    Omit<GenerationTelemetryTransition, "from_part_id" | "to_part_id"> & {
      from_part_id?: string | null;
      to_part_id?: string | null;
    }
  > | null;
};

export const toJsonValue = (value: unknown): JsonValue | undefined => {
  if (value === null || typeof value === "string" || typeof value === "number" || typeof value === "boolean") {
    return value;
  }

  if (Array.isArray(value)) {
    return value.map((item) => toJsonValue(item)).filter((item): item is JsonValue => item !== undefined);
  }

  if (typeof value === "object") {
    const objectValue: JsonObject = {};
    for (const [key, item] of Object.entries(value)) {
      const converted = toJsonValue(item);
      if (converted !== undefined) {
        objectValue[key] = converted;
      }
    }
    return objectValue;
  }

  return undefined;
};

export const toJsonObject = (value: unknown): JsonObject => {
  const converted = toJsonValue(value);
  return converted && typeof converted === "object" && !Array.isArray(converted) ? converted : {};
};

/**
 * Text-only projection for workflow event JSON context (`event.request.messages`)
 * only. Never a typed provider request source: the resolved stream payload is
 * reconstructed separately from the caller's requestBuilder, not from this output.
 */
export const buildRequestMessagePayload = (message: Message): JsonObject => {
  const textContent = extractDisplayText(message);
  const parts: JsonObject[] = [{ type: "text", text: textContent }];
  return {
    role: message.role,
    text_content: textContent,
    parts,
  };
};

export interface StreamFinishedTelemetryPayload {
  generation: {
    time_to_first_token_ms: DurationMilliseconds | null;
    generation_duration_ms: DurationMilliseconds | null;
    tokens_used: number | null;
  };
  parts: Record<PartId, { generated_duration_ms: DurationMilliseconds | null; source: string | null }>;
  transitions: Array<{
    from_part_id: PartId | null;
    to_part_id: PartId | null;
    kind: string;
    at: string | null;
  }>;
}

type PartDurationMap = StreamFinishedTelemetryPayload["parts"];
type TransitionList = StreamFinishedTelemetryPayload["transitions"];

const buildPartDurations = (telemetry: StreamFinishedTelemetryInput): PartDurationMap => {
  const parts: PartDurationMap = {};
  if (!telemetry.part_telemetry) return parts;
  for (const [key, pt] of Object.entries(telemetry.part_telemetry)) {
    const id = parseTelemetryPartId(key);
    if (!id) continue;
    const startMs = pt.generated_started_at ? new Date(pt.generated_started_at).getTime() : null;
    const endMs = pt.generated_completed_at ? new Date(pt.generated_completed_at).getTime() : null;
    parts[id] = {
      generated_duration_ms: startMs !== null && endMs !== null ? parseDurationMilliseconds(endMs - startMs) : null,
      source: pt.source ?? null,
    };
  }
  return parts;
};

const parseTelemetryPartId = (value: string | null | undefined): PartId | null => {
  if (!value) return null;
  try {
    return parsePartId(value);
  } catch {
    return null;
  }
};

const buildTransitions = (telemetry: StreamFinishedTelemetryInput): TransitionList =>
  telemetry.transition_telemetry?.map((t) => ({
    from_part_id: parseTelemetryPartId(t.from_part_id),
    to_part_id: parseTelemetryPartId(t.to_part_id),
    kind: t.kind,
    at: t.at ?? null,
  })) ?? [];

export const buildStreamFinishedTelemetry = (
  telemetry: StreamFinishedTelemetryInput | null | undefined,
  status: StreamFinishedStatus,
  tokensUsed?: number | null,
): StreamFinishedTelemetryPayload | null => {
  if (status === "error" || !telemetry) return null;

  const startedAt = telemetry.started_at ? new Date(telemetry.started_at).getTime() : null;
  const completedAt = telemetry.completed_at ? new Date(telemetry.completed_at).getTime() : null;
  const generation_duration_ms =
    startedAt !== null && completedAt !== null ? parseDurationMilliseconds(completedAt - startedAt) : null;

  return {
    generation: {
      time_to_first_token_ms: telemetry.time_to_first_token_ms ?? null,
      generation_duration_ms,
      tokens_used: tokensUsed ?? null,
    },
    parts: buildPartDurations(telemetry),
    transitions: buildTransitions(telemetry),
  };
};

export const buildSubmittedMessageParts = (message: Message): SubmittedMessageParts => {
  const textParts: SubmittedMessageParts = (message.parts ?? []).flatMap((part) => {
    if ("text" in part && typeof part.text === "string") {
      return [{ type: "text", text: part.text }];
    }
    return [];
  });
  return textParts.length > 0 ? textParts : [{ type: "text", text: extractDisplayText(message) }];
};

import { MESSAGE_ROLE } from "@/types/api/contracts.gen";
import type { ContextWindowSource, InputLimitSource, ModelResponse } from "@/types/api/types.gen";
import type { Message } from "@/types/chat";
import type { WireModelId } from "@/types/semantic-types.gen";
import { resolveGenerationOutcome } from "../messages/generationOutcome";

export type ContextUsageDisplay =
  | {
      status: "known";
      usedTokens: number;
      windowTokens: number;
      percentage: number;
      sourceKey: ContextWindowSource;
    }
  | {
      status: "known-streaming";
      usedTokens: number;
      windowTokens: number;
      percentage: number;
      sourceKey: ContextWindowSource;
    }
  | {
      status: "window-only";
      windowTokens: number;
      sourceKey: ContextWindowSource;
      reasonKey: "usageUnavailable";
    }
  | {
      status: "input-limit-only";
      usedTokens: number;
      limitTokens: number;
      percentage: number;
      sourceKey: InputLimitSource;
    }
  | {
      status: "unknown";
      reasonKey: "windowUnknown";
    };

export type ContextUsageModelInfo = Pick<
  ModelResponse,
  "context_window_tokens" | "context_window_source" | "input_limit_tokens" | "input_limit_source"
>;

const isEligibleAssistantGeneration = (message: Message, selectedModel: WireModelId | null): boolean => {
  if (message.isStreaming) return false;
  if (!selectedModel) return false;
  if (message.generation_request?.model !== selectedModel) return false;
  return resolveGenerationOutcome(message) === null;
};

/**
 * Evaluates only the last assistant message on the active branch, never falling back to
 * an earlier generation. A streaming, aborted, failed, or model-mismatched last assistant message
 * must surface as unknown rather than resurrecting a stale earlier snapshot.
 */
const findLastAssistantGeneration = (
  activeBranchMessages: Message[],
  selectedModel: WireModelId | null,
): Message | undefined => {
  for (let i = activeBranchMessages.length - 1; i >= 0; i -= 1) {
    const message = activeBranchMessages[i];
    if (!message) continue;
    if (message.role !== MESSAGE_ROLE.ASSISTANT) return undefined;
    return isEligibleAssistantGeneration(message, selectedModel) ? message : undefined;
  }
  return undefined;
};

/**
 * A pending next turn covers both an in-flight streaming assistant message and the brief
 * window right after a response-generating user submission, before the streaming assistant
 * placeholder has been added to the branch. The explicit pending signal is required because
 * a user message can also be authored without requesting a response.
 */
const isNextTurnPending = (lastMessage: Message | undefined, isGenerationPending: boolean): boolean =>
  Boolean(lastMessage) &&
  ((lastMessage?.role === MESSAGE_ROLE.ASSISTANT && lastMessage.isStreaming === true) ||
    (lastMessage?.role === MESSAGE_ROLE.USER && isGenerationPending));

/**
 * When the active branch's last message indicates a pending next turn (streaming, or a fresh
 * response-generating user message), looks back for the most recent completed, model-matching,
 * non-aborted, non-failed assistant generation. Its total_tokens is a strict lower bound for the pending
 * turn's context usage, since the same branch only accumulates context between turns.
 */
const findPreviousCompletedAssistantGeneration = (
  activeBranchMessages: Message[],
  selectedModel: WireModelId | null,
  isGenerationPending: boolean,
): Message | undefined => {
  const lastMessage = activeBranchMessages.at(-1);
  if (!isNextTurnPending(lastMessage, isGenerationPending)) return undefined;
  for (let i = activeBranchMessages.length - 2; i >= 0; i -= 1) {
    const message = activeBranchMessages[i];
    if (!message) continue;
    if (message.role !== MESSAGE_ROLE.ASSISTANT) continue;
    return isEligibleAssistantGeneration(message, selectedModel) ? message : undefined;
  }
  return undefined;
};

const roundToOneDecimal = (value: number): number => Math.round(value * 10) / 10;

type UsageColorStop = {
  percentage: number;
  colorVar: "--success-foreground" | "--warning-foreground" | "--destructive";
};

const CONTEXT_USAGE_WARNING_PERCENT = 70;
const CONTEXT_USAGE_CRITICAL_PERCENT = 90;
const CONTEXT_USAGE_MAX_PERCENT = 100;

const USAGE_COLOR_STOPS: readonly UsageColorStop[] = [
  { percentage: 0, colorVar: "--success-foreground" },
  { percentage: CONTEXT_USAGE_WARNING_PERCENT, colorVar: "--success-foreground" },
  { percentage: CONTEXT_USAGE_CRITICAL_PERCENT, colorVar: "--warning-foreground" },
  { percentage: CONTEXT_USAGE_MAX_PERCENT, colorVar: "--destructive" },
];

/**
 * Maps usage percentage to a CSS color-mix() expression that continuously blends between the
 * success/warning/destructive theme tokens, so the same stop set stays correct in light and
 * dark mode without hardcoding raw HSL values here.
 */
export const getUsageColor = (percentage: number): string => {
  const clamped = Math.min(Math.max(percentage, 0), CONTEXT_USAGE_MAX_PERCENT);
  let lower = USAGE_COLOR_STOPS[0];
  let upper = USAGE_COLOR_STOPS[USAGE_COLOR_STOPS.length - 1];
  for (let i = 0; i < USAGE_COLOR_STOPS.length - 1; i += 1) {
    const from = USAGE_COLOR_STOPS[i];
    const to = USAGE_COLOR_STOPS[i + 1];
    if (clamped >= from.percentage && clamped <= to.percentage) {
      lower = from;
      upper = to;
      break;
    }
  }
  if (lower.colorVar === upper.colorVar) return `var(${lower.colorVar})`;
  const span = upper.percentage - lower.percentage;
  const upperWeight = span === 0 ? 0 : ((clamped - lower.percentage) / span) * CONTEXT_USAGE_MAX_PERCENT;
  if (upperWeight <= 0) return `var(${lower.colorVar})`;
  if (upperWeight >= CONTEXT_USAGE_MAX_PERCENT) return `var(${upper.colorVar})`;
  return `color-mix(in hsl, var(${upper.colorVar}) ${upperWeight}%, var(${lower.colorVar}))`;
};

/**
 * Only the last assistant message on the branch is eligible, and only when it is a completed
 * generation matching the currently selected model; a streaming last message falls back to
 * the previous completed generation's total_tokens as a lower bound (known-streaming) when
 * available; aborted, failed, model-mismatched, or usage-missing messages surface as window-only
 * instead of reusing an earlier snapshot.
 */
const deriveContextWindowUsage = (
  activeBranchMessages: Message[],
  selectedModel: WireModelId | null,
  windowTokens: number,
  windowSource: ContextWindowSource,
  isGenerationPending: boolean,
): ContextUsageDisplay => {
  const lastGeneration = findLastAssistantGeneration(activeBranchMessages, selectedModel);
  const usedTokens = lastGeneration?.generation_result?.token_usage?.total_tokens ?? null;
  if (usedTokens != null) {
    const percentage = roundToOneDecimal((usedTokens / windowTokens) * CONTEXT_USAGE_MAX_PERCENT);
    return { status: "known", usedTokens, windowTokens, percentage, sourceKey: windowSource };
  }
  const previousGeneration = findPreviousCompletedAssistantGeneration(
    activeBranchMessages,
    selectedModel,
    isGenerationPending,
  );
  const lowerBoundTokens = previousGeneration?.generation_result?.token_usage?.total_tokens ?? null;
  if (lowerBoundTokens != null) {
    const percentage = roundToOneDecimal((lowerBoundTokens / windowTokens) * CONTEXT_USAGE_MAX_PERCENT);
    return {
      status: "known-streaming",
      usedTokens: lowerBoundTokens,
      windowTokens,
      percentage,
      sourceKey: windowSource,
    };
  }
  return { status: "window-only", windowTokens, sourceKey: windowSource, reasonKey: "usageUnavailable" };
};

/**
 * Derives an active-branch context usage snapshot for the composer indicator.
 */
export const deriveContextUsageDisplay = (params: {
  activeBranchMessages: Message[];
  selectedModel: WireModelId | null;
  currentModel: ContextUsageModelInfo | undefined;
  isGenerationPending?: boolean;
}): ContextUsageDisplay => {
  const { activeBranchMessages, selectedModel, currentModel, isGenerationPending = false } = params;

  const windowTokens = currentModel?.context_window_tokens ?? null;
  const windowSource = currentModel?.context_window_source ?? null;

  if (windowTokens != null && windowSource != null) {
    return deriveContextWindowUsage(
      activeBranchMessages,
      selectedModel,
      windowTokens,
      windowSource,
      isGenerationPending,
    );
  }

  const limitTokens = currentModel?.input_limit_tokens ?? null;
  const limitSource = currentModel?.input_limit_source ?? null;
  if (limitTokens != null && limitSource != null) {
    const lastGeneration = findLastAssistantGeneration(activeBranchMessages, selectedModel);
    const usedTokens = lastGeneration?.generation_result?.token_usage?.prompt_tokens ?? null;
    if (usedTokens == null) {
      return { status: "unknown", reasonKey: "windowUnknown" };
    }
    const percentage = roundToOneDecimal((usedTokens / limitTokens) * CONTEXT_USAGE_MAX_PERCENT);
    return { status: "input-limit-only", usedTokens, limitTokens, percentage, sourceKey: limitSource };
  }

  return { status: "unknown", reasonKey: "windowUnknown" };
};

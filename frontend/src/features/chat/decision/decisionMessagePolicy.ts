import type { MessageActionCommands } from "@/features/chat/messages/actions/MessageActionCommands.types";
import type { DecisionInputPart, DecisionOutputPart } from "@/types/api/types.gen";
import type { Message } from "@/types/chat";
import { summarizeDecisionInput, summarizeDecisionOutput } from "./decisionSummary";

type MessagePart = Message["parts"][number];

const isDecisionInputPart = (part: MessagePart): part is DecisionInputPart => part.type === "decision_input";
const isDecisionOutputPart = (part: MessagePart): part is DecisionOutputPart => part.type === "decision_output";

export const findDecisionInput = (message: Message): DecisionInputPart | undefined =>
  message.parts.find(isDecisionInputPart);
export const findDecisionOutput = (message: Message): DecisionOutputPart | undefined =>
  message.parts.find(isDecisionOutputPart);

export const isDecisionMessage = (message: Message): boolean =>
  message.parts.some((part) => isDecisionInputPart(part) || isDecisionOutputPart(part));

/**
 * Text for copy actions. A Decision card has no display text, so it copies a deterministic summary
 * instead of an empty string. The summary is display content only and never reaches a provider.
 */
export const decisionCopyText = (message: Message): string | null => {
  const summaries = message.parts.flatMap((part) => {
    if (isDecisionInputPart(part)) return [summarizeDecisionInput(part)];
    if (isDecisionOutputPart(part)) return [summarizeDecisionOutput(part)];
    return [];
  });
  return summaries.length > 0 ? summaries.join("\n\n") : null;
};

/**
 * Fixed action policy. Generic edit, resend, regenerate and continue treat a message as editable text and
 * would drop or corrupt typed Decision parts, so Decision messages only keep copy and delete. The dedicated
 * reuse action exists only on a request message and opens its captured input for editing.
 */
export const resolveMessageActionsForDecision = (
  message: Message,
  actions: MessageActionCommands,
): MessageActionCommands => {
  const { onCopyMessage, onDeleteMessage, onDeleteMessageWithSiblings, onReuseDecisionInput } = actions;
  if (!isDecisionMessage(message)) {
    return stripReuse(actions);
  }
  const reusable = Boolean(findDecisionInput(message) && onReuseDecisionInput);
  return {
    onCopyMessage,
    ...(onDeleteMessage ? { onDeleteMessage } : {}),
    ...(onDeleteMessageWithSiblings ? { onDeleteMessageWithSiblings } : {}),
    ...(reusable ? { onReuseDecisionInput } : {}),
  };
};

const stripReuse = (actions: MessageActionCommands): MessageActionCommands => {
  if (!actions.onReuseDecisionInput) return actions;
  const { onReuseDecisionInput: _omitted, ...rest } = actions;
  return rest;
};

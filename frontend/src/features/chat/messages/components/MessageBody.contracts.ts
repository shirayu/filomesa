// *.contracts.ts: props types and resolve*Contracts functions for the sibling component (not a compatibility layer).

import type { MessageActionCommands } from "@/features/chat/messages/actions";
import type { DecisionInputPart } from "@/types/api/types.gen";
import type { Message } from "@/types/chat";
import type { MessageReasoningDisplay, MessageSearchHighlight } from "../ChatMessageItem.types";
import type { MessageEditingActions, MessageEditingState } from "../hooks/useMessageEditing.types";

export type MessageBodyProps = {
  message: Message;
  isEditing: boolean;
  interaction: {
    canEnterEditMode: boolean;
    /** Any generation is in flight, so generation starters such as continue must stay disabled. */
    isGenerationBusy?: boolean;
    persistedMutationUnavailableReason?: string;
    search?: MessageSearchHighlight;
    /** Request of the Decision pair this message answers; lets a result card show its questions. */
    pairedDecisionInput?: DecisionInputPart;
  };
  reasoning: MessageReasoningDisplay;
  editing: MessageEditingState;
  editingActions: MessageEditingActions;
  actions: Pick<MessageActionCommands, "onContinue" | "onCopyMessage" | "onRegenerate">;
};

export function resolveMessageBodyContracts(props: MessageBodyProps) {
  return {
    resolvedActions: props.actions,
    resolvedReasoning: props.reasoning,
    resolvedEditing: props.editing,
    resolvedEditingActions: props.editingActions,
  };
}

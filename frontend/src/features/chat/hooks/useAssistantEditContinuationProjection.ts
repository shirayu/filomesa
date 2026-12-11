import { useCallback, useMemo, useState } from "react";
import type {
  AssistantEditContinuationProjection,
  BeginAssistantEditContinuationProjectionInput,
} from "@/features/chat/hooks/selectors/chatSelectors";
import { selectMessagesWithAssistantEditContinuationProjection } from "@/features/chat/hooks/selectors/chatSelectors";
import type { ChatTree, Message } from "@/types/chat";

export type { BeginAssistantEditContinuationProjectionInput };

export const useAssistantEditContinuationProjection = ({
  chatTree,
  branchMessages,
}: {
  chatTree: ChatTree;
  branchMessages: Message[];
}) => {
  const [projection, setProjection] = useState<AssistantEditContinuationProjection | null>(null);

  const displayBranchMessages = useMemo(
    () => selectMessagesWithAssistantEditContinuationProjection(chatTree, branchMessages, projection),
    [branchMessages, chatTree, projection],
  );
  const projectedMessageIds = useMemo(() => new Set(projection?.carriedMessageIds ?? []), [projection]);

  const begin = useCallback((nextProjection: BeginAssistantEditContinuationProjectionInput) => {
    setProjection(nextProjection.carriedMessageIds.length === 0 ? null : nextProjection);
  }, []);

  const clear = useCallback((operationToken: symbol) => {
    setProjection((current) => (current?.operationToken === operationToken ? null : current));
  }, []);

  const reset = useCallback(() => {
    setProjection(null);
  }, []);

  return {
    assistantEditContinuationProjection: projection,
    displayBranchMessages,
    projectedAssistantEditContinuationMessageIds: projectedMessageIds,
    beginAssistantEditContinuationProjection: begin,
    clearAssistantEditContinuationProjection: clear,
    resetAssistantEditContinuationProjection: reset,
  };
};

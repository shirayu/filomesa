import { FINISH_REASON } from "@/types/api/contracts.gen";
import type { UseChatFacadeOptions } from "./useChatFacade.types";
import type { StreamingGenerationData } from "./useChatStreaming";

export const shouldTriggerStreamTerminalReconciliation = (
  data: StreamingGenerationData,
  currentSessionId: UseChatFacadeOptions["currentSessionId"],
): boolean => {
  if (!currentSessionId) {
    return false;
  }
  if (data.generation_result?.finish_reason === FINISH_REASON.ABORTED) {
    return false;
  }
  if (data.local_partial_failure?.session_id === currentSessionId) {
    return true;
  }
  if (!data.persisted_message || !data.persisted_chat_message) {
    return false;
  }
  return data.persisted_chat_message.session_id === currentSessionId;
};

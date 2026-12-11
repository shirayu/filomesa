import { PRESENTATION_ORIGIN_KIND } from "@/types/api/contracts.gen";
import type { SessionId } from "@/types/semantic-types.gen";
import type { SettledSessionHistoryView } from "../sessions/chatHistoryQueryTypes";
import { classifyPresentationOrigin } from "./presentationOriginContract";
import { REMOTE_PRESENTATION_PROVENANCE, type RemotePresentationProvenance } from "./remotePresentationContract";
import type { SessionHistorySyncMark } from "./useChatPageEffects.sessionHistory";

export const syncProvenanceForHistoryApply = (
  mark: SessionHistorySyncMark | null,
  sessionId: SessionId,
  historyData: SettledSessionHistoryView,
): RemotePresentationProvenance => {
  if (mark?.kind !== "session" || mark.sessionId !== sessionId) {
    return REMOTE_PRESENTATION_PROVENANCE.initial;
  }
  const origin = classifyPresentationOrigin({
    sessionId,
    actionSettlement: historyData.runtime_history.action_settlement,
  });
  if (origin === PRESENTATION_ORIGIN_KIND.LOCAL_PROVEN) {
    return REMOTE_PRESENTATION_PROVENANCE["local-proven"];
  }
  return REMOTE_PRESENTATION_PROVENANCE.unknown;
};

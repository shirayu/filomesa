import type { RuntimeHistorySettledResponse } from "@/types/api/types.gen";
import type { SessionRevision, SettlementGeneration } from "@/types/semantic-types.gen";
import type {
  RemotePresentationGraphShapeKind,
  RemotePresentationOutcomeKind,
  RemotePresentationUnsafeReasonKind,
} from "./remotePresentationContract";
import type { RemotePresentationProvenance } from "./remotePresentationProvenanceContract";

export interface RemotePresentationDebugInfo {
  readonly outcome: RemotePresentationOutcomeKind;
  readonly unsafeReasonKinds: readonly RemotePresentationUnsafeReasonKind[];
  readonly graphShape: RemotePresentationGraphShapeKind;
  readonly isFollowing: boolean;
  readonly isStreaming: boolean;
  readonly hasPersistedMutationInFlight: boolean;
  readonly hasDirtyOptimisticState: boolean;
  readonly hasMessageEditDraft: boolean;
  readonly justFinishedAwaitingReconciliation: boolean;
  readonly provenance: RemotePresentationProvenance;
  readonly revision: SessionRevision;
  readonly settlementGeneration: SettlementGeneration;
  readonly selection: RuntimeHistorySettledResponse["selection"];
}

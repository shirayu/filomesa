import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { CHAT_BOUNDARY_KEYS } from "@/features/chat/shared/chatBoundaryKey";
import { useAdjustStateOnChange } from "@/hooks/useAdjustStateOnChange";
import { useLatestRef } from "@/hooks/useLatestRef";
import type { ModelResponse } from "@/types/api/types.gen";
import type { Message } from "@/types/chat";
import type { ChatBoundaryKey, WireModelId } from "@/types/semantic-types.gen";
import {
  COMPOSER_KIND,
  type ComposerKind,
  classifyLoadedContent,
  isBranchExtension,
  lastDecisionInputModel,
} from "./chatModelChoice";

export interface ChatModelChoiceDeps {
  boundaryKey: ChatBoundaryKey;
  isTempMode: boolean;
  /** Every message of the session, all branches; classifies the content. */
  allMessages: readonly Message[];
  /** Active branch in root-to-tail order; initializes the Decision model. */
  branchMessages: readonly Message[];
  /** False while the session content is still loading, so neither kind is known yet. */
  contentReady: boolean;
  chatModels: ModelResponse[];
  decisionModels: ModelResponse[];
  selectedChatModel: WireModelId | null;
  /** Existing chat selection path; persists the default model exactly as before. */
  selectChatModel: (modelId: WireModelId) => void;
  moveToNewConversation: () => void;
}

export interface PendingKindSwitch {
  modelId: WireModelId;
  targetKind: ComposerKind;
}

interface KindIntent {
  boundaryKey: ChatBoundaryKey;
  kind: ComposerKind;
}

/**
 * Page-local owner of the model choice shared by chat and Decision models. The loaded content decides
 * the composer for a non-empty session; the page selection only decides it for an empty one and is
 * not persisted. Decision selections never write the default model.
 */
export const useChatModelChoice = ({
  boundaryKey,
  isTempMode,
  allMessages,
  branchMessages,
  contentReady,
  chatModels,
  decisionModels,
  selectedChatModel,
  selectChatModel,
  moveToNewConversation,
}: ChatModelChoiceDeps) => {
  const [intent, setIntent] = useState<KindIntent>(() => ({
    boundaryKey,
    kind: (contentReady ? classifyLoadedContent(allMessages) : null) ?? COMPOSER_KIND.CHAT,
  }));
  const [decisionModelId, setDecisionModelId] = useState<WireModelId | null>(null);
  const [pending, setPending] = useState<PendingKindSwitch | null>(null);
  const lastBranchRef = useRef<{ boundaryKey: ChatBoundaryKey; ids: string[] } | null>(null);
  const branchRef = useLatestRef(branchMessages);

  const contentKind = contentReady ? classifyLoadedContent(allMessages) : null;
  const intentKind = intent.boundaryKey === boundaryKey ? intent.kind : COMPOSER_KIND.CHAT;
  const kind: ComposerKind = contentKind ?? intentKind;

  // Once content exists it owns the kind; the intent mirrors it so emptying the session keeps the last use.
  const mirrorContentKind = () => {
    if (contentKind === null) return;
    setIntent((current) =>
      current.boundaryKey === boundaryKey && current.kind === contentKind
        ? current
        : { boundaryKey, kind: contentKind },
    );
  };
  useAdjustStateOnChange(contentKind, mirrorContentKind);
  useAdjustStateOnChange(boundaryKey, mirrorContentKind);

  // The Decision model is initialized on session open or active-branch change only; appends, explicit
  // choices and catalog refreshes never re-run it.
  const branchIdsKey = branchMessages.map((message) => message.id ?? "").join("|");
  // biome-ignore lint/correctness/useExhaustiveDependencies: branchIdsKey is the branch identity; the messages are read through a ref
  useEffect(() => {
    if (contentKind !== COMPOSER_KIND.DECISION) return;
    const ids = branchRef.current.map((message) => message.id ?? "");
    const previous = lastBranchRef.current;
    lastBranchRef.current = { boundaryKey, ids };
    if (previous && previous.boundaryKey === boundaryKey && isBranchExtension(previous.ids, ids)) return;
    const model = lastDecisionInputModel(branchRef.current);
    if (model !== null) setDecisionModelId(model);
  }, [contentKind, boundaryKey, branchIdsKey]);

  const catalogModels = useMemo(() => [...chatModels, ...decisionModels], [chatModels, decisionModels]);
  const kindOfModel = useCallback(
    (modelId: WireModelId): ComposerKind =>
      decisionModels.some((model) => model.id === modelId) ? COMPOSER_KIND.DECISION : COMPOSER_KIND.CHAT,
    [decisionModels],
  );

  const apply = useCallback(
    (modelId: WireModelId, targetKind: ComposerKind, nextBoundaryKey: ChatBoundaryKey) => {
      setIntent({ boundaryKey: nextBoundaryKey, kind: targetKind });
      if (targetKind === COMPOSER_KIND.DECISION) {
        setDecisionModelId(modelId);
      } else {
        selectChatModel(modelId);
      }
    },
    [selectChatModel],
  );

  const select = useCallback(
    (modelId: WireModelId) => {
      if (!contentReady) return;
      const targetKind = kindOfModel(modelId);
      if (contentKind !== null && targetKind !== contentKind) {
        setPending({ modelId, targetKind });
        return;
      }
      apply(modelId, targetKind, boundaryKey);
    },
    [apply, boundaryKey, contentKind, contentReady, kindOfModel],
  );

  const confirmSwitch = useCallback(() => {
    if (!pending) return;
    // A saved chat moves to the "new" boundary; a temporary chat is reset in place.
    const nextBoundaryKey = isTempMode ? boundaryKey : CHAT_BOUNDARY_KEYS.new;
    apply(pending.modelId, pending.targetKind, nextBoundaryKey);
    setPending(null);
    moveToNewConversation();
  }, [apply, boundaryKey, isTempMode, moveToNewConversation, pending]);

  const cancelSwitch = useCallback(() => setPending(null), []);

  const selectedModelId = kind === COMPOSER_KIND.DECISION ? decisionModelId : selectedChatModel;

  return {
    kind,
    isContentReady: contentReady,
    catalogModels,
    selectedModelId,
    decisionModelId,
    setDecisionModelId,
    select,
    pendingSwitch: pending,
    confirmSwitch,
    cancelSwitch,
  };
};

export type ChatModelChoice = ReturnType<typeof useChatModelChoice>;

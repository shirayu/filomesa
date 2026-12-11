import { extractDisplayText } from "@/features/chat/messages/components/messageItemUtils";
import {
  createSourceEditAttachmentOrder,
  type EditMessageCommand,
  type EditMessageResult,
  getEditSubmitPolicy,
  haveSameAudioParts,
  haveSameImageParts,
  haveSameTextAttachmentParts,
  isEditedContentValid,
  isPersistedMessageRole,
} from "@/features/chat/messages/editing";
import { collectActiveDescendantNodes, flattenChatTree } from "@/features/chat/messages/tree";
import type { PersistenceEvidence } from "@/features/chat/persistence/evidence";
import { type ChatBoundaryKey, createChatBoundaryKeyForSessionState } from "@/features/chat/shared/chatBoundaryKey";
import { MESSAGE_ROLE, PERSISTED_MUTATION_STEP_KIND } from "@/types/api/contracts.gen";
import type { TextAttachmentPart } from "@/types/api/types.gen";
import type { Message, RenderableImagePart, RenderableInputAudioPart } from "@/types/chat";
import type { MessageId, SessionId } from "@/types/semantic-types.gen";
import type { MessageActionDependencies } from "./useChatMessageActionsTypes";
import { buildEditedSiblingMessage } from "./useChatMessageActionsUtils";
import { buildCopiedDescendantMessages } from "./useChatMessageEditCopyUtils";
import {
  SAVED_USER_MESSAGE_HISTORY_OWNERSHIP,
  type SavedUserMessageHistoryOwnership,
  type SaveEditedMessageResult,
} from "./useChatMessageEditPersistence";
import type {
  EvidenceByPersistedActionStep,
  MessageIdByPersistedActionStep,
  PersistedMessageActionResult,
} from "./useChatPersistedActionOutcome";

interface Dependencies {
  chatTree: MessageActionDependencies["chatTree"];
  messages: MessageActionDependencies["messages"];
  activeMessageId?: MessageId | null;
  isTempMode: boolean;
  currentSessionId?: SessionId;
  addMessage: (message: Message) => void;
  setActiveMessageId: (id: MessageId | null) => void;
  saveEditedMessage: (
    message: Message,
    source: Message,
    historyOwnership: SavedUserMessageHistoryOwnership,
    copiedDescendants?: readonly Message[],
  ) => Promise<SaveEditedMessageResult | null>;
  triggerAssistantResponse: (
    message: Message,
    messageId: MessageId,
    sourceId: MessageId | null,
  ) => Promise<PersistedMessageActionResult>;
}

// biome-ignore lint/complexity/noExcessiveCognitiveComplexity: validation owns the complete edit command contract
const validateCommand = (command: EditMessageCommand, boundaryKey: ChatBoundaryKey): EditMessageResult | null => {
  if (command.boundaryKey !== boundaryKey) return { status: "rejected", reason: "boundary" };
  if (!isPersistedMessageRole(command.source.role)) return { status: "rejected", reason: "role" };
  if (!isEditedContentValid(command.textContent, command.imageParts, command.textAttachmentParts, command.audioParts)) {
    return { status: "rejected", reason: "invalid" };
  }
  const sourceImages =
    command.source.parts?.filter(
      (part): part is RenderableImagePart => part.type === "image" && "media_type" in part,
    ) ?? [];
  const sourceAudios =
    command.source.parts?.filter(
      (part): part is RenderableInputAudioPart => part.type === "input_audio" && "media_type" in part,
    ) ?? [];
  const sourceTextAttachments =
    command.source.parts?.filter((part): part is TextAttachmentPart => part.type === "text_attachment") ?? [];
  const hasImageChanges = !haveSameImageParts(sourceImages, command.imageParts);
  const hasAudioChanges = !haveSameAudioParts(sourceAudios, command.audioParts);
  const hasTextAttachmentChanges = !haveSameTextAttachmentParts(sourceTextAttachments, command.textAttachmentParts);
  const sourceOrder = createSourceEditAttachmentOrder(command.source);
  const hasExplicitAttachmentOrder = command.attachmentOrder !== undefined;
  const attachmentOrder = command.attachmentOrder ?? [
    ...sourceOrder,
    ...command.imageParts
      .slice(sourceImages.length)
      .map((_, index) => ({ key: `legacy:image:${index}`, kind: "image" as const })),
    ...command.audioParts
      .slice(sourceAudios.length)
      .map((_, index) => ({ key: `legacy:audio:${index}`, kind: "audio" as const })),
    ...command.textAttachmentParts
      .slice(sourceTextAttachments.length)
      .map((_, index) => ({ key: `legacy:text:${index}`, kind: "text" as const })),
  ];
  const orderKeys = new Set(attachmentOrder.map((entry) => entry.key));
  const sourceKinds = new Map(sourceOrder.map((entry) => [entry.key, entry.kind]));
  const orderCounts = {
    image: attachmentOrder.filter((entry) => entry.kind === "image").length,
    audio: attachmentOrder.filter((entry) => entry.kind === "audio").length,
    text: attachmentOrder.filter((entry) => entry.kind === "text").length,
  };
  const hasValidOrder =
    attachmentOrder.length ===
      command.imageParts.length + command.audioParts.length + command.textAttachmentParts.length &&
    orderKeys.size === attachmentOrder.length &&
    orderCounts.image === command.imageParts.length &&
    orderCounts.audio === command.audioParts.length &&
    orderCounts.text === command.textAttachmentParts.length &&
    attachmentOrder.every((entry) => !entry.key.startsWith("source:") || sourceKinds.get(entry.key) === entry.kind);
  const resolvedOrderKeys = command.orderedAttachments?.map((entry) => entry.key) ?? [];
  const resolvedImageParts = command.orderedAttachments?.flatMap((entry) =>
    entry.kind === "image" && entry.part.type === "image" ? [entry.part] : [],
  );
  const resolvedAudioParts = command.orderedAttachments?.flatMap((entry) =>
    entry.kind === "audio" && entry.part.type === "input_audio" ? [entry.part] : [],
  );
  const resolvedTextAttachmentParts = command.orderedAttachments?.flatMap((entry) =>
    entry.kind === "text" && entry.part.type === "text_attachment" ? [entry.part] : [],
  );
  const hasValidResolvedOrder =
    !hasExplicitAttachmentOrder ||
    attachmentOrder.length === 0 ||
    (command.orderedAttachments !== undefined &&
      resolvedOrderKeys.length === attachmentOrder.length &&
      resolvedOrderKeys.every((key, index) => key === attachmentOrder[index]?.key) &&
      haveSameImageParts(resolvedImageParts ?? [], command.imageParts) &&
      haveSameAudioParts(resolvedAudioParts ?? [], command.audioParts) &&
      haveSameTextAttachmentParts(resolvedTextAttachmentParts ?? [], command.textAttachmentParts) &&
      command.orderedAttachments.every((entry) => {
        const expectedKind =
          entry.part.type === "input_audio" ? "audio" : entry.part.type === "text_attachment" ? "text" : "image";
        return entry.kind === expectedKind;
      }));
  if (hasExplicitAttachmentOrder && (!hasValidOrder || !hasValidResolvedOrder))
    return { status: "rejected", reason: "invalid" };
  const hasOrderChanges =
    hasExplicitAttachmentOrder &&
    (attachmentOrder.length !== sourceOrder.length ||
      attachmentOrder.some((entry, index) => {
        const sourceEntry = sourceOrder[index];
        return sourceEntry ? sourceEntry.key !== entry.key : true;
      }));
  const hasAttachmentChanges = hasImageChanges || hasAudioChanges || hasTextAttachmentChanges || hasOrderChanges;
  if (extractDisplayText(command.source) === command.textContent && !hasAttachmentChanges) {
    return { status: "unchanged" };
  }
  if (command.action === "save-and-submit" && !getEditSubmitPolicy(command.source.role, hasAttachmentChanges).allowed) {
    return { status: "rejected", reason: "role" };
  }
  return null;
};

const successResult = (
  action: EditMessageCommand["action"],
  messageId: MessageId | null | undefined,
  afterSave?: () => void,
  persistenceEvidence?: PersistenceEvidence,
  persistenceEvidenceByStep?: EvidenceByPersistedActionStep,
  expectedMessageIdByStep?: MessageIdByPersistedActionStep,
): EditMessageResult => {
  if (!messageId) return { status: "failed", error: new Error("EDIT_MESSAGE_ID_MISSING"), retryable: false };
  return {
    status: action === "save-and-submit" ? "saved-and-submitted" : "saved",
    messageId,
    afterSave,
    persistenceEvidence,
    persistenceEvidenceByStep,
    expectedMessageIdByStep,
  };
};

const submitEditedUserMessage = async (
  deps: Dependencies,
  command: EditMessageCommand,
  sibling: Message,
  finalId: MessageId,
  editPersistenceEvidence?: PersistenceEvidence,
): Promise<EditMessageResult | null> => {
  if (command.action !== "save-and-submit" || sibling.role !== MESSAGE_ROLE.USER) {
    return null;
  }
  const submitOutcome = await deps.triggerAssistantResponse(sibling, finalId, command.source.id);
  if (submitOutcome.status === "failed") {
    return { status: "saved-and-submitted", messageId: finalId, saveStatus: "failed" };
  }
  if (submitOutcome.status === "aborted") {
    return { status: "saved-and-submitted", messageId: finalId, saveStatus: "aborted" };
  }
  return submitOutcome.status === "saved"
    ? {
        status: "saved-and-submitted",
        messageId: finalId,
        saveStatus: "saved",
        persistenceEvidenceByStep: {
          ...(editPersistenceEvidence && editPersistenceEvidence.kind !== "not-required"
            ? { [PERSISTED_MUTATION_STEP_KIND.MESSAGE_SAVE]: editPersistenceEvidence }
            : {}),
          ...submitOutcome.evidenceByStep,
        },
        expectedMessageIdByStep: {
          [PERSISTED_MUTATION_STEP_KIND.MESSAGE_SAVE]: finalId,
          ...submitOutcome.expectedMessageIdByStep,
        },
        expectedDeletedSourceMessageIdByStep: submitOutcome.expectedDeletedSourceMessageIdByStep,
      }
    : null;
};

const historyOwnershipForEditAction = (action: EditMessageCommand["action"]): SavedUserMessageHistoryOwnership =>
  action === "save-and-submit"
    ? SAVED_USER_MESSAGE_HISTORY_OWNERSHIP.STREAM_REQUEST_INPUT
    : SAVED_USER_MESSAGE_HISTORY_OWNERSHIP.SAVE_ONLY_TERMINAL;

const saveEditedSibling = async (
  deps: Dependencies,
  sibling: Message,
  source: Message,
  historyOwnership: SavedUserMessageHistoryOwnership,
  copiedDescendants: readonly Message[],
): Promise<{
  finalId: MessageId | null | undefined;
  message: Message;
  afterSave?: () => void;
  persistenceEvidence?: PersistenceEvidence;
} | null> => {
  if (deps.isTempMode) {
    return { finalId: sibling.id, message: sibling };
  }
  const saveResult = await deps.saveEditedMessage(sibling, source, historyOwnership, copiedDescendants);
  if (saveResult === null) return null;
  return {
    finalId: saveResult.messageId,
    message: saveResult.message,
    afterSave: saveResult.afterSave,
    persistenceEvidence: saveResult.persistenceEvidence,
  };
};

const buildEditDescendants = (deps: Dependencies, command: EditMessageCommand, sibling: Message): Message[] => {
  if (!command.keepDescendants) return [];
  const activeDescendants = collectActiveDescendantNodes(
    deps.chatTree,
    command.source.id!,
    deps.activeMessageId ?? deps.messages.at(-1)?.id ?? null,
  ).map((node) => node.message);
  const reservedIds = new Set(flattenChatTree(deps.chatTree).flatMap((message) => (message.id ? [message.id] : [])));
  return buildCopiedDescendantMessages(sibling, activeDescendants, reservedIds);
};

export const createEditMessageAction =
  (deps: Dependencies) =>
  async (command: EditMessageCommand): Promise<EditMessageResult> => {
    const validation = validateCommand(
      command,
      createChatBoundaryKeyForSessionState({ isTempMode: deps.isTempMode, currentSessionId: deps.currentSessionId }),
    );
    if (validation) return validation;
    const sibling = buildEditedSiblingMessage(
      command.source,
      command.textContent,
      command.imageParts,
      command.textAttachmentParts,
      command.audioParts,
      command.attachmentOrder,
      command.orderedAttachments,
    );
    const copiedDescendants = buildEditDescendants(deps, command, sibling);
    const newMessages = [sibling, ...copiedDescendants];
    newMessages.forEach((message) => {
      deps.addMessage(message);
    });
    deps.setActiveMessageId(newMessages.at(-1)?.id ?? null);
    const saveResult = await saveEditedSibling(
      deps,
      sibling,
      command.source,
      historyOwnershipForEditAction(command.action),
      copiedDescendants,
    );
    if (saveResult === null) return { status: "failed", error: new Error("EDIT_SAVE_FAILED"), retryable: true };
    const { finalId, message: savedSibling, afterSave, persistenceEvidence } = saveResult;
    const evidenceByStep =
      persistenceEvidence && persistenceEvidence.kind !== "not-required"
        ? ({ [PERSISTED_MUTATION_STEP_KIND.MESSAGE_SAVE]: persistenceEvidence } as const)
        : undefined;
    const expectedMessageIdByStep = finalId
      ? ({ [PERSISTED_MUTATION_STEP_KIND.MESSAGE_SAVE]: finalId } as const)
      : undefined;
    const submitResult = finalId
      ? await submitEditedUserMessage(deps, command, savedSibling, finalId, persistenceEvidence)
      : null;
    if (submitResult) {
      return submitResult;
    }
    return successResult(
      command.action,
      finalId,
      afterSave,
      persistenceEvidence,
      evidenceByStep,
      expectedMessageIdByStep,
    );
  };

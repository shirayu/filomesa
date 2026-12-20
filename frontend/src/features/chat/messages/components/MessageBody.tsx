import type { KeyboardEvent, MouseEvent, ReactNode } from "react";
import { lazy, memo, Suspense, useState } from "react";
import { useTranslation } from "react-i18next";
import { Markdown } from "@/components/ui/markdown";
import { useAttachmentIngestionFeedback } from "@/features/chat/attachments/useAttachmentIngestionFeedback";
import { MessageDecisionCards } from "@/features/chat/decision/DecisionResultCards";
import { isDecisionMessage } from "@/features/chat/decision/decisionMessagePolicy";
import { getTextAttachmentPartIdentity } from "@/features/chat/messages/editing";
import { cn } from "@/lib/utils";
import { MESSAGE_ROLE } from "@/types/api/contracts.gen";
import { highlightText } from "@/utils/highlight";
import { useContinueUnavailableReason } from "../continueAvailability";
import type { OrderedMessageAttachmentPart } from "./MessageAttachmentSections";
import { type MessageBodyProps, resolveMessageBodyContracts } from "./MessageBody.contracts";
import {
  ingestDroppedEditFiles,
  isImagePart,
  isInputAudioPart,
  isTextAttachmentPart,
  MessageAttachmentDisplaySections,
} from "./MessageBody.helpers";
import { ReasoningBlock } from "./MessageBodyReasoningBlock";
import { MessageContextSelectionBadge } from "./MessageContextSelectionBadge";
import { MessageFinishNotice } from "./MessageFinishNotice";
import {
  STRUCTURED_OUTPUT_VIEW,
  StructuredOutputUnparseableNotice,
  type StructuredOutputView,
  StructuredOutputViewToggle,
} from "./MessageStructuredOutputNotice";
import { resolveMessageFinishNotice } from "./messageFinishNotice";
import {
  extractDisplayText,
  extractReasoningText,
  getRoleStyle,
  hasTextSelectionWithin,
  isWithinInteractiveElement,
} from "./messageItemUtils";
import {
  resolveStructuredOutputDisplay,
  STRUCTURED_OUTPUT_DISPLAY_KIND,
  toJsonCodeFence,
} from "./structuredOutputDisplay";

const InlineMessageEditor = lazy(() =>
  import("../editors").then((module) => ({ default: module.InlineMessageEditor })),
);

const renderMessageDisplayText = (displayText: string, search: MessageBodyProps["interaction"]["search"]): ReactNode =>
  search?.query
    ? highlightText(displayText, search.query, {
        exactQuery: true,
        activeMatchStart: search.activeMatchStart ?? undefined,
      })
    : displayText;

const MessageTextBody = ({
  message,
  displayText,
  renderedDisplayText,
  search,
}: {
  message: MessageBodyProps["message"];
  displayText: string;
  renderedDisplayText: ReactNode;
  search: MessageBodyProps["interaction"]["search"];
}) => {
  const [structuredView, setStructuredView] = useState<StructuredOutputView>(STRUCTURED_OUTPUT_VIEW.FORMATTED);
  if (displayText.length === 0 && isDecisionMessage(message)) return null;
  if (message.role !== MESSAGE_ROLE.ASSISTANT) {
    return <div className="whitespace-pre-wrap break-words overflow-wrap-anywhere">{renderedDisplayText}</div>;
  }
  // Search indexes the raw text, so an active search always shows the raw text.
  const structured = search?.query ? null : resolveStructuredOutputDisplay(message, displayText);
  if (structured?.kind === STRUCTURED_OUTPUT_DISPLAY_KIND.FORMATTED) {
    const showFormatted = structuredView === STRUCTURED_OUTPUT_VIEW.FORMATTED;
    return (
      <>
        <StructuredOutputViewToggle view={structuredView} onViewChange={setStructuredView} />
        <Markdown isStreaming={false}>
          {showFormatted ? toJsonCodeFence(structured.formattedText) : displayText}
        </Markdown>
      </>
    );
  }
  return (
    <>
      <Markdown
        isStreaming={message.isStreaming}
        highlightQuery={search?.query}
        highlightActiveMatchStart={search?.activeMatchStart ?? undefined}
      >
        {displayText}
      </Markdown>
      {structured?.kind === STRUCTURED_OUTPUT_DISPLAY_KIND.UNPARSEABLE && <StructuredOutputUnparseableNotice />}
    </>
  );
};

function MessageBodyImpl(props: MessageBodyProps) {
  const { message, isEditing, interaction } = props;
  const {
    canEnterEditMode,
    isGenerationBusy = false,
    persistedMutationUnavailableReason,
    search,
    pairedDecisionInput,
  } = interaction;
  const { t } = useTranslation();
  const continueUnavailableReason = useContinueUnavailableReason(message);
  const { resolvedActions, resolvedReasoning, resolvedEditing, resolvedEditingActions } =
    resolveMessageBodyContracts(props);
  const { onContinue: resolvedOnContinue, onCopyMessage: resolvedOnCopyMessage } = resolvedActions;
  const { isExpanded: resolvedIsReasoningExpanded, onExpandedChange: resolvedOnReasoningExpandedChange } =
    resolvedReasoning;
  const {
    editedContent: resolvedEditedContent,
    initialTextAttachmentEditorKey: resolvedInitialTextAttachmentEditorKey,
    isSavingEdit: resolvedIsSavingEdit,
    isDiscardDialogOpen: resolvedIsDiscardDialogOpen,
    editTextareaRef: resolvedEditTextareaRef,
    editingTargetRef: resolvedEditingTargetRef,
    editAttachments: resolvedEditAttachments,
    editAudioAttachments: resolvedEditAudioAttachments,
    editTextAttachments: resolvedEditTextAttachments,
    editDropDisplay: resolvedEditDropDisplay,
    attachmentOrder: resolvedEditAttachmentOrder,
    editLibraryAttachments: resolvedEditLibraryAttachments = [],
  } = resolvedEditing;
  const {
    setEditedContent: resolvedSetEditedContent,
    saveEdit: resolvedSaveEdit,
    saveEditWithDescendants: resolvedSaveEditWithDescendants,
    saveEditAndSubmit: resolvedSaveEditAndSubmit,
    cancelEdit: resolvedCancelEdit,
    confirmDiscard: resolvedConfirmDiscard,
    setIsDiscardDialogOpen: resolvedSetIsDiscardDialogOpen,
    handleEditContainerBlur: resolvedHandleEditContainerBlur,
    registerEditFieldset: resolvedRegisterEditFieldset,
    setIsAttachMenuOpen: resolvedSetIsAttachMenuOpen,
    setIsTextAttachmentEditorDirty: resolvedSetIsTextAttachmentEditorDirty,
    startEdit: onStartEdit,
    editAttachments: editAttachmentActions,
    editAudioAttachments: editAudioAttachmentActions,
    editTextAttachments: editTextAttachmentActions,
    addLibraryAttachment: resolvedAddLibraryAttachment,
    getLibraryAttachmentDisabledReason: resolvedGetLibraryAttachmentDisabledReason,
    removeLibraryAttachment: resolvedRemoveLibraryAttachment,
    reorderAttachments: resolvedReorderAttachments,
  } = resolvedEditingActions;
  const finishNotice = isEditing ? null : resolveMessageFinishNotice(message);
  const reasoningText = extractReasoningText(message);
  const hasReasoningText = reasoningText.length > 0;
  const displayText = extractDisplayText(message);
  const renderedDisplayText = renderMessageDisplayText(displayText, search);
  const hasStartedMainContent = displayText.length > 0;
  // lint: primitive-type-exempt - client-side UI identifier
  const reasoningRegionId = message.id ? `message-reasoning-${message.id}` : undefined;
  const showReasoningSpinner = Boolean(
    message.isStreaming && message.role === MESSAGE_ROLE.ASSISTANT && hasReasoningText && !hasStartedMainContent,
  );
  const showInlineSpinner = message.isStreaming && !showReasoningSpinner;
  const attachmentParts = message.parts.filter(
    (part): part is OrderedMessageAttachmentPart =>
      isImagePart(part) || isTextAttachmentPart(part) || isInputAudioPart(part),
  );
  const { reportIngestion } = useAttachmentIngestionFeedback();

  const startEditFromInteraction = (target: HTMLElement | null, container: HTMLElement) => {
    if (isWithinInteractiveElement(target) || hasTextSelectionWithin(container)) return;
    onStartEdit(message);
  };

  const messageInteractionProps = canEnterEditMode
    ? {
        role: "button" as const,
        tabIndex: 0,
        onClick: (event: MouseEvent<HTMLDivElement>) => {
          startEditFromInteraction(event.target instanceof HTMLElement ? event.target : null, event.currentTarget);
        },
        onKeyDown: (event: KeyboardEvent<HTMLDivElement>) => {
          if (event.key === "Enter" || event.key === " ") {
            event.preventDefault();
            onStartEdit(message);
          }
        },
        "aria-label": t("chat.actions.edit"),
      }
    : undefined;

  return (
    <div
      className={cn(
        "rounded-lg text-body",
        !isEditing && "px-3 py-2",
        getRoleStyle(message.role),
        canEnterEditMode && "cursor-text",
      )}
      {...(messageInteractionProps ?? {})}
    >
      {isEditing ? (
        <Suspense fallback={null}>
          <InlineMessageEditor
            message={message}
            initialTextAttachmentEditorKey={resolvedInitialTextAttachmentEditorKey}
            editing={{
              editedContent: resolvedEditedContent,
              textareaRef: resolvedEditTextareaRef,
              isSaving: resolvedIsSavingEdit,
              onContentChange: resolvedSetEditedContent,
              onContainerBlur: resolvedHandleEditContainerBlur,
              boundary: {
                registerFieldset: resolvedRegisterEditFieldset,
                onAttachMenuOpenChange: resolvedSetIsAttachMenuOpen,
                onTextAttachmentEditorDirtyChange: resolvedSetIsTextAttachmentEditorDirty,
              },
              targetRef: resolvedEditingTargetRef,
            }}
            saveActions={{
              onSave: resolvedSaveEdit,
              onSaveWithDescendants: resolvedSaveEditWithDescendants,
              onSubmit: resolvedSaveEditAndSubmit,
              onCancel: resolvedCancelEdit,
              canKeepDescendants: resolvedEditing.canKeepDescendants,
              showAssistantContinue: Boolean(resolvedOnContinue),
              persistedMutationUnavailableReason,
            }}
            discardDialog={{
              isOpen: resolvedIsDiscardDialogOpen,
              onConfirm: resolvedConfirmDiscard,
              onOpenChange: resolvedSetIsDiscardDialogOpen,
            }}
            attachments={{
              imageState: resolvedEditAttachments,
              imageActions: editAttachmentActions,
              audioState: resolvedEditAudioAttachments,
              audioActions: editAudioAttachmentActions,
              textState: resolvedEditTextAttachments,
              textActions: editTextAttachmentActions,
              attachmentOrder: resolvedEditAttachmentOrder,
              libraryAttachments: resolvedEditLibraryAttachments,
              onRemoveLibraryAttachment: resolvedRemoveLibraryAttachment,
              onReorder: resolvedReorderAttachments,
              onAddLibraryAttachment: resolvedAddLibraryAttachment,
              getLibraryAttachmentDisabledReason: resolvedGetLibraryAttachmentDisabledReason,
            }}
            drop={{
              display: resolvedEditDropDisplay,
              onFilesSelected: (files) => {
                void ingestDroppedEditFiles(
                  files,
                  editAttachmentActions,
                  editAudioAttachmentActions,
                  editTextAttachmentActions,
                  reportIngestion,
                );
              },
            }}
          />
        </Suspense>
      ) : (
        <>
          {message.role === MESSAGE_ROLE.ASSISTANT && hasReasoningText && (
            <ReasoningBlock
              reasoningText={reasoningText}
              reasoningRegionId={reasoningRegionId}
              isExpanded={resolvedIsReasoningExpanded}
              onExpandedChange={resolvedOnReasoningExpandedChange}
              showSpinner={showReasoningSpinner}
              isStreaming={message.isStreaming}
              onCopy={resolvedOnCopyMessage}
              t={t}
            />
          )}
          <MessageDecisionCards message={message} pairedInput={pairedDecisionInput} />
          <MessageTextBody
            message={message}
            displayText={displayText}
            renderedDisplayText={renderedDisplayText}
            search={search}
          />
          {showInlineSpinner && (
            <span className="inline-block w-1 h-4 bg-primary animate-pulse ml-1 align-middle animate-spin" />
          )}
          {finishNotice && (
            <MessageFinishNotice
              notice={finishNotice}
              messageId={message.id}
              onContinue={resolvedOnContinue}
              continueDisabled={
                isGenerationBusy || Boolean(persistedMutationUnavailableReason) || Boolean(continueUnavailableReason)
              }
              continueDisabledReason={persistedMutationUnavailableReason ?? continueUnavailableReason}
            />
          )}
          <MessageContextSelectionBadge message={message} isVisible={!isEditing} />
        </>
      )}
      <MessageAttachmentDisplaySections
        isEditing={isEditing}
        message={message}
        attachmentParts={attachmentParts}
        labelImages={t("chat.attachment.receivedImages")}
        labelAudio={t("chat.attachment.receivedAudio")}
        labelTextAttachments={t("chat.attachment.receivedTextAttachments")}
        onEditTextAttachment={
          canEnterEditMode
            ? (part) => onStartEdit(message, { textAttachmentIdentity: getTextAttachmentPartIdentity(part) })
            : undefined
        }
      />
    </div>
  );
}

export const MessageBody = memo(MessageBodyImpl);
MessageBody.displayName = "MessageBody";

import { forwardRef, useCallback, useEffect, useImperativeHandle, useState } from "react";
import { useTranslation } from "react-i18next";
import { useModalActivity } from "@/components/ui/modal-activity";
import { filesToAttachmentItems } from "@/features/chat/attachments/attachmentIngestion";
import { getExistingMediaAdmissionReason, mediaItemToAttachment } from "@/features/chat/attachments/mediaSelection";
import { ChatComposerFooter } from "@/features/chat/components/ChatComposerFooter";
import { ChatRecoveryStatus } from "@/features/chat/components/ChatRecoveryStatus";
import { isComposerSendable } from "@/features/chat/components/composerSendGate";
import { hasTemporaryExpiringAttachments } from "@/features/chat/components/tempChatExpiry";
import { useComposerDecisionBinding } from "@/features/chat/decision/useComposerDecisionBinding";
import { useClientImageResizeStrategy } from "@/features/chat/hooks/clientImageResizeStrategy";
import {
  getComposerAttachmentAdmissionState,
  useComposerAttachments,
} from "@/features/chat/hooks/useComposerAttachments";
import { useComposerTextHandlers } from "@/features/chat/hooks/useComposerTextHandlers";
import { useComposerDirty } from "@/hooks/useComposerDirty";
import { useTempChatReset } from "@/hooks/useTempChatReset";
import { useUserSetting } from "@/hooks/useUserSetting";
import { cn } from "@/lib/utils";
import { USER_SETTING_DEFAULTS } from "@/types/api/contracts.gen";
import type { MediaResponseItem } from "@/types/api/types.gen";
import type { MediaAssetId } from "@/types/semantic-types.gen";
import type { ChatComposerHandle, ChatComposerProps } from "./ChatComposer.types";
import { getComposerMessageStatus } from "./composerMessageTextLimit";
import { useChatComposerDropTarget } from "./useChatComposerDropTarget";
import { useComposerTextDraftPersistence } from "./useComposerTextDraftPersistence";
import { useStructuredOutputInvalidMessage } from "./useStructuredOutputInvalidMessage";

export type { ChatComposerHandle, ChatComposerProps } from "./ChatComposer.types";

export const ChatComposer = forwardRef<ChatComposerHandle, ChatComposerProps>(
  ({ identity, conversation, authoring, commands, transfer, view, decision }, ref) => {
    const { t } = useTranslation();
    const [isMediaLibraryOpen, setIsMediaLibraryOpen] = useState(false);
    const { isModalActive } = useModalActivity();
    const { setting, isLoading: isSettingLoading } = useUserSetting();
    const draftPersistenceEnabled =
      setting.settings.chat.composer_text_draft_persistence_enabled ??
      USER_SETTING_DEFAULTS.settings.chat.composer_text_draft_persistence_enabled;
    const { inputValue, updateComposerText, updateComposerTextFromCurrent } = useComposerTextDraftPersistence({
      identity,
      isTempMode: authoring.isTempMode,
      isSettingLoading,
      enabled: draftPersistenceEnabled,
    });
    const imageAttachDisabled = Boolean(authoring.imageAttachDisabled);
    const audioAttachDisabled = Boolean(authoring.audioAttachDisabled);
    const clientImageResizeStrategy = useClientImageResizeStrategy(setting);
    const {
      orderedAttachments = [],
      reorderAttachments,
      addExistingMedia,
      removeExistingMedia,
      removeAudio,
      removeImage,
      retryAudioUpload,
      retryImageUpload,
      removeTextFile,
      restoreTextFile,
      editTextFile,
      prepareSend,
      clearAll,
      discardAll,
      handleItems,
      attachPastedText,
      dropAvailability,
      isAtImageLimit,
      getPendingKeys,
      flushPendingDeleteKeys,
    } = useComposerAttachments({
      clientImageResizeEffective:
        setting.client_image_resize_effective ?? USER_SETTING_DEFAULTS.client_image_resize_effective,
      clientImageResizePolicy: setting.client_image_resize_policy,
      clientImageResizeStrategy,
      messageTextMaxBytes: setting.message_text_max_bytes,
      messageText: inputValue,
      attachDisabled: isSettingLoading,
      imageAttachDisabled,
      audioAttachDisabled,
    });
    const messageStatus = getComposerMessageStatus(inputValue, orderedAttachments, setting, t);
    const { isUploading, hasFailedImages, hasFailedAudios, exceedsLimit, validationMessage } = messageStatus;
    const structuredOutputInvalidMessage = useStructuredOutputInvalidMessage(authoring.structuredOutput);
    const onFilesSelected = useCallback((files: FileList) => handleItems(filesToAttachmentItems(files)), [handleItems]);
    const decisionBinding = useComposerDecisionBinding({
      decision,
      orderedAttachments,
      prepareSend,
      discardAll,
      onFilesSelected,
      onOpenMediaLibrary: () => setIsMediaLibraryOpen(true),
      isLoading: authoring.isLoading,
      isAttachDisabled: isSettingLoading || isAtImageLimit,
      imageAttachDisabled,
      isSettingLoading,
    });
    const { registerResetHandler } = useTempChatReset();
    const { setDirty, registerDraftDiscardHandler } = useComposerDirty();

    useImperativeHandle(
      ref,
      () => ({
        fillText: updateComposerText,
      }),
      [updateComposerText],
    );
    const canSendMessage = isComposerSendable({
      inputValue,
      attachmentCount: orderedAttachments.length,
      isUploading,
      hasFailedImages,
      hasFailedAudios,
      exceedsLimit,
      isModalActive,
      mutationUnavailable: Boolean(authoring.persistedMutationUnavailableReason),
      structuredOutputInvalid: structuredOutputInvalidMessage !== undefined,
    });
    const handleSendMessage = useCallback(() => {
      if (!canSendMessage) return;
      const { content, attachmentParts } = prepareSend(inputValue);
      commands.onSendMessage(content, attachmentParts.length > 0 ? attachmentParts : undefined, () => {
        updateComposerText("");
        clearAll();
      });
    }, [canSendMessage, inputValue, commands, prepareSend, clearAll, updateComposerText]);

    const { handlePasteText, handleRestoreTextFile } = useComposerTextHandlers({
      attachDisabled: isSettingLoading,
      longTextPasteAutoAttachThresholdBytes: setting.settings.attachments.long_text_paste_auto_attach_threshold_bytes,
      attachPastedText,
      restoreTextFile,
      setInputValue: updateComposerTextFromCurrent,
    });

    const discardComposerDraft = useCallback(() => {
      discardAll();
      updateComposerText("");
    }, [discardAll, updateComposerText]);
    useEffect(() => {
      return registerResetHandler(discardComposerDraft);
    }, [registerResetHandler, discardComposerDraft]);
    useEffect(() => {
      return registerDraftDiscardHandler(discardComposerDraft);
    }, [registerDraftDiscardHandler, discardComposerDraft]);
    useEffect(() => {
      // biome-ignore lint/nursery/useReactCompiler: publishes composer dirtiness to the owning context
      setDirty({
        hasText: inputValue !== "",
        hasImages: orderedAttachments.length > 0,
      });
    }, [inputValue, orderedAttachments.length, setDirty]);
    useEffect(() => {
      return () => {
        setDirty({ hasText: false, hasImages: false });
      };
    }, [setDirty]);
    useEffect(() => {
      const flushPendingMedia = () => {
        flushPendingDeleteKeys(getPendingKeys());
      };
      window.addEventListener("pagehide", flushPendingMedia);
      // lint: navigation-leave-guard-exempt - flushes pending media cleanup without blocking navigation
      window.addEventListener("beforeunload", flushPendingMedia);
      return () => {
        window.removeEventListener("pagehide", flushPendingMedia);
        window.removeEventListener("beforeunload", flushPendingMedia);
      };
    }, [getPendingKeys, flushPendingDeleteKeys]);

    const {
      pendingExportDrop,
      clearPendingDrop,
      display: dropDisplay,
    } = useChatComposerDropTarget({
      availability: dropAvailability,
      onItems: handleItems,
      onImport: transfer.onImport,
      onImportData: transfer.onImportData,
    });

    const getMediaLibraryItemDisabledReason = useCallback(
      (item: MediaResponseItem) => {
        const attachment = mediaItemToAttachment(item);
        if (!attachment) return null;
        return getExistingMediaAdmissionReason({
          attachment,
          ...getComposerAttachmentAdmissionState(orderedAttachments),
          imageAttachDisabled,
          audioAttachDisabled,
        });
      },
      [audioAttachDisabled, imageAttachDisabled, orderedAttachments],
    );
    return (
      <section
        className={cn(
          "relative flex-shrink-0 px-2 pb-2 pt-2 transition-colors md:p-4",
          dropDisplay.isAvailable && "bg-amber-50 ring-2 ring-inset ring-amber-500 dark:bg-amber-950",
          dropDisplay.isTargeted && !dropDisplay.isAvailable && "bg-destructive/10 ring-2 ring-inset ring-destructive",
          view?.className,
        )}
        aria-label={t("chat.attachment.composerLabel")}
        data-image-drop-target-active={dropDisplay.isTargeted}
      >
        {authoring.recoveryStatus ? (
          <div
            data-testid="chat-recovery-status"
            data-recovery-reason="canonical-update-required"
            data-recovery-phase={authoring.recoveryStatus.phase}
            role="status"
            aria-live="polite"
          >
            <ChatRecoveryStatus snapshot={authoring.recoveryStatus} />
          </div>
        ) : null}
        <ChatComposerFooter
          textareaRef={view?.textareaRef}
          workflow={{
            authoring,
            commands,
            transfer,
            contextUsage: conversation.contextUsage,
            hasMessages: conversation.messages.length > 0,
            t,
            isSendDisabled: !canSendMessage,
            sendDisabledTitle:
              authoring.persistedMutationUnavailableReason ??
              structuredOutputInvalidMessage ??
              (hasFailedImages || hasFailedAudios ? t("chat.attachment.failedSendBlocked") : undefined),
            isAttachButtonDisabled: isSettingLoading || isAtImageLimit,
            isSettingLoading,
            onFilesSelected,
            onOpenMediaLibrary: () => setIsMediaLibraryOpen(true),
          }}
          slots={{
            attachments: {
              dropStatus: dropDisplay.isTargeted
                ? { isAvailable: dropDisplay.isAvailable, unavailableReason: dropDisplay.unavailableReason, t }
                : undefined,
              previews: {
                audio: {
                  onRemove: removeAudio,
                  onRetry: (clientId) => void retryAudioUpload(clientId),
                },
                images: {
                  onRemove: removeImage,
                  onRetry: (clientId) => void retryImageUpload(clientId),
                },
                text: {
                  onRemove: removeTextFile,
                  onRestore: handleRestoreTextFile,
                  onEdit: editTextFile,
                },
                existing: { onRemove: removeExistingMedia },
                orderedItems: orderedAttachments,
                onReorder: reorderAttachments,
              },
              temporaryWarning: {
                visible: Boolean(authoring.isTempMode && hasTemporaryExpiringAttachments(orderedAttachments)),
                warning: { retentionHours: setting.temporary_attachment_retention_hours, t },
              },
            },
            decisionPanel: decisionBinding.panel,
            input: {
              inputValue,
              onInputChange: updateComposerText,
              onSendMessage: handleSendMessage,
              onPasteText: handlePasteText,
              isLoading: authoring.isLoading || Boolean(authoring.isPreparing),
              canSend: canSendMessage,
              className:
                "border-none bg-transparent px-1 shadow-none ring-offset-0 focus-visible:ring-0 focus-visible:ring-offset-0",
            },
            validationMessage: validationMessage ?? structuredOutputInvalidMessage,
            mediaLibrary: {
              open: isMediaLibraryOpen,
              onOpenChange: setIsMediaLibraryOpen,
              getItemDisabledReason: getMediaLibraryItemDisabledReason,
              selectedAssetIds: new Set<MediaAssetId>(
                orderedAttachments.flatMap((item) => (item.kind === "existing" ? [item.item.assetId] : [])),
              ),
              onSelect: (item) => {
                if (addExistingMedia?.(item)) setIsMediaLibraryOpen(false);
              },
            },
            exportPrompt: {
              pendingExportDrop,
              clearPendingDrop,
              onImport: transfer.onImport,
              onImportData: transfer.onImportData,
              onAttach:
                pendingExportDrop?.kind === "document" ? (file) => handleItems([{ kind: "file", file }]) : undefined,
            },
          }}
        />
      </section>
    );
  },
);

import { X } from "lucide-react";
import { useCallback, useEffect, useMemo, useRef } from "react";
import { useTranslation } from "react-i18next";
import { Button } from "@/components/ui/button";
import { AttachmentReorderHandle } from "@/features/chat/components/AttachmentReorderHandle";
import { InlineTextAttachmentEditorPanel } from "@/features/chat/components/InlineTextAttachmentEditorPanel";
import { TextAttachmentChip } from "@/features/chat/components/TextAttachmentChip";
import { TextAttachmentDiscardDialog } from "@/features/chat/components/TextAttachmentDiscardDialog";
import { useInlineTextAttachmentEditorSwitch } from "@/features/chat/components/useInlineTextAttachmentEditorSwitch";
import { attachmentFilenameClassName } from "@/features/chat/messages/components/attachmentFilename";
import {
  getTextAttachmentPartIdentity,
  pendingEditAttachmentKey,
  sourceEditAttachmentKey,
} from "@/features/chat/messages/editing";
import type { TextAttachmentPart } from "@/types/api/types.gen";
import type { TextAttachmentIdentity } from "@/types/semantic-types.gen";
import {
  type EditAttachmentPreviewProps,
  type EditAttachmentReorder,
  resolveEditAttachmentPreviewContracts,
} from "./EditAttachmentPreview.contracts";
import { EditAudioAttachmentPreview } from "./EditAudioAttachmentPreview";
import { EditImageAttachmentPreview } from "./EditImageAttachmentPreview";
import { buildPreviewOrder } from "./editAttachmentPreviewOrder";

export const EditAttachmentPreview = (props: EditAttachmentPreviewProps) => {
  const { disabled, textEditor } = props;
  const initialOpenTextAttachmentKey = textEditor?.initialOpenTextAttachmentKey ?? null;
  const onInlineTextAttachmentDirtyChange = textEditor?.onDirtyChange;
  const { t } = useTranslation();
  const {
    resolvedEditAttachments,
    resolvedEditAttachmentActions,
    resolvedEditAudioAttachments,
    resolvedEditAudioAttachmentActions,
    resolvedEditTextAttachments,
    resolvedEditTextAttachmentActions,
  } = resolveEditAttachmentPreviewContracts(props);
  const attachmentOrder = props.source?.attachmentOrder ?? [];
  const libraryAttachments = props.library?.attachments ?? [];
  const { retainedImageParts: retainedImages, pendingImages } = resolvedEditAttachments;
  const { retainedAudioParts: retainedAudios, pendingAudios } = resolvedEditAudioAttachments;
  const {
    removeRetained: onRemoveRetainedAudio,
    removePending: onRemovePendingAudio,
    retryPending: onRetryPendingAudio,
  } = resolvedEditAudioAttachmentActions;
  const { retainedTextAttachmentParts: retainedTextAttachments, pendingTextFiles } = resolvedEditTextAttachments;
  const {
    removeRetained: onRemoveRetainedTextAttachment,
    removePending: onRemovePendingTextFile,
    editRetained: onEditRetainedTextAttachment,
    editPending: onEditPendingTextFile,
  } = resolvedEditTextAttachmentActions;
  // Tracks the current identity for each retained text attachment preview
  // session, keyed by the identity captured when the inline editor was opened. A
  // filename change on an id-less part shifts getTextAttachmentPartIdentity's
  // `filename:`-fallback value (see textFileIngestion.ts's SaveResult), so a
  // second Save within the same still-open editor session must target the
  // fresh identity rather than the one closed over at open-time. Cleared
  // per-render is unnecessary: stale entries for identities no longer
  // rendered are harmless (never looked up again) and bounded by attachment
  // count, so no cleanup effect is needed.
  const currentIdentityRef = useRef<Map<TextAttachmentIdentity, TextAttachmentIdentity>>(new Map());
  const {
    activeEditor,
    closeActiveEditor,
    confirmDiscard,
    isDiscardDialogOpen,
    requestOpenEditor,
    setDirty,
    setIsDiscardDialogOpen,
  } = useInlineTextAttachmentEditorSwitch(onInlineTextAttachmentDirtyChange);
  const consumedInitialOpenKeyRef = useRef<TextAttachmentIdentity | null>(null);

  const previewOrder = useMemo(
    () => buildPreviewOrder(props.source?.message?.parts ?? [], attachmentOrder),
    [attachmentOrder, props.source?.message?.parts],
  );

  const previewStyle = (key: string) => ({ order: previewOrder.get(key) ?? Number.MAX_SAFE_INTEGER });
  const getReorder = (key: string): EditAttachmentReorder | undefined => {
    if (!props.library?.onReorder || attachmentOrder.length === 0) return undefined;
    const index = attachmentOrder.findIndex((entry) => entry.key === key);
    return index < 0 ? undefined : { index, count: attachmentOrder.length, onReorder: props.library.onReorder };
  };

  const openRetainedTextAttachment = useCallback(
    // biome-ignore lint/nursery/useReactCompiler: the rule cannot preserve this memoization although useExhaustiveDependencies accepts the list as complete
    (part: TextAttachmentPart, identity: TextAttachmentIdentity) => {
      currentIdentityRef.current.set(identity, identity);
      const item = { filename: part.filename, text: part.text };
      if (!onEditRetainedTextAttachment) {
        return;
      }
      // lint: closed-contract-boundary-exempt - editor switch key is a generic UI multiplexing key across producers
      requestOpenEditor({
        key: identity,
        item,
        onSave: (newText: string, newFilename: string) => {
          const target = currentIdentityRef.current.get(identity) ?? identity;
          const result = onEditRetainedTextAttachment(target, newText, newFilename);
          if (result.ok) currentIdentityRef.current.set(identity, result.identity);
          return result;
        },
      });
    },
    // biome-ignore lint/nursery/useReactCompiler: the rule cannot preserve this memoization although useExhaustiveDependencies accepts the list as complete
    [onEditRetainedTextAttachment, requestOpenEditor],
  );

  useEffect(() => {
    if (!initialOpenTextAttachmentKey) return;
    if (activeEditor?.key === initialOpenTextAttachmentKey) return;
    if (consumedInitialOpenKeyRef.current === initialOpenTextAttachmentKey) return;
    const part = retainedTextAttachments.find(
      (candidate) => getTextAttachmentPartIdentity(candidate) === initialOpenTextAttachmentKey,
    );
    if (!part) return;
    consumedInitialOpenKeyRef.current = initialOpenTextAttachmentKey;
    openRetainedTextAttachment(part, initialOpenTextAttachmentKey);
  }, [activeEditor?.key, initialOpenTextAttachmentKey, openRetainedTextAttachment, retainedTextAttachments]);

  if (
    retainedImages.length === 0 &&
    pendingImages.length === 0 &&
    retainedAudios.length === 0 &&
    pendingAudios.length === 0 &&
    retainedTextAttachments.length === 0 &&
    pendingTextFiles.length === 0 &&
    libraryAttachments.length === 0
  ) {
    return null;
  }

  return (
    <>
      <ul className="flex flex-wrap gap-2 p-0" aria-label={t("chat.attachment.editPreviewListLabel")}>
        <EditImageAttachmentPreview
          image={{ state: resolvedEditAttachments, actions: resolvedEditAttachmentActions }}
          disabled={disabled}
          getPreviewStyle={previewStyle}
          getReorder={getReorder}
        />
        <EditAudioAttachmentPreview
          audio={{ retainedAudios, pendingAudios }}
          disabled={disabled}
          actions={{ onRemoveRetainedAudio, onRemovePendingAudio, onRetryPendingAudio }}
          getPreviewStyle={(key) => previewStyle(key)}
          getReorder={getReorder}
        />
        {libraryAttachments.map((attachment) => (
          <li
            key={attachment.clientId}
            style={previewStyle(`library:${attachment.kind}:${attachment.clientId}`)}
            data-attachment-reorder-index={getReorder(`library:${attachment.kind}:${attachment.clientId}`)?.index}
            className="relative flex w-full max-w-md items-center gap-2 rounded border border-border bg-muted/40 p-2"
          >
            {getReorder(`library:${attachment.kind}:${attachment.clientId}`) && !disabled && (
              <AttachmentReorderHandle
                targetSelector="[data-attachment-reorder-index]"
                {...getReorder(`library:${attachment.kind}:${attachment.clientId}`)!}
              />
            )}
            {attachment.kind === "image" && (
              <div className="relative size-16 shrink-0 overflow-hidden">
                <img
                  src={attachment.previewUrl ?? undefined}
                  alt={attachment.name}
                  className="size-16 object-cover"
                  draggable={false}
                />
                <span className={attachmentFilenameClassName("always", "overlay")} title={attachment.name}>
                  {attachment.name}
                </span>
              </div>
            )}
            {attachment.kind === "audio" && <span className="min-w-0 flex-1 break-all text-sm">{attachment.name}</span>}
            {/* lint: button-size-exempt - compact remove control matches the attachment row affordance */}
            <Button
              type="button"
              variant="secondary"
              size="icon-sm"
              className="h-7 w-7 shrink-0 rounded-full"
              disabled={disabled}
              onClick={() => props.library?.onRemove?.(attachment.clientId)}
              aria-label={t("chat.attachment.removeImage", { name: attachment.name })}
            >
              <X className="h-4 w-4" />
            </Button>
          </li>
        ))}
        {retainedTextAttachments.map((part, index) => {
          const identity = getTextAttachmentPartIdentity(part);
          const isActive = activeEditor?.key === identity;
          return (
            <TextAttachmentChip
              key={identity}
              filename={part.filename}
              widthClassName="w-40"
              isActive={isActive}
              listItem={{
                style: previewStyle(sourceEditAttachmentKey(part)),
                reorderIndex: getReorder(sourceEditAttachmentKey(part))?.index,
                leading:
                  getReorder(sourceEditAttachmentKey(part)) && !disabled ? (
                    <AttachmentReorderHandle
                      targetSelector="[data-attachment-reorder-index]"
                      {...getReorder(sourceEditAttachmentKey(part))!}
                    />
                  ) : undefined,
              }}
              onClick={() => {
                openRetainedTextAttachment(part, identity);
              }}
              actions={
                // lint: button-size-exempt - round overlay badge sized to the attachment chip corner, not the icon size scale
                <Button
                  type="button"
                  variant="secondary"
                  size="icon"
                  className="absolute right-0.5 top-0.5 h-5 w-5 rounded-full p-0"
                  disabled={disabled}
                  onClick={() => onRemoveRetainedTextAttachment?.(identity)}
                  aria-label={t("chat.attachment.removeRetainedImage", { index: index + 1 })}
                >
                  <X className="h-3 w-3" />
                </Button>
              }
            />
          );
        })}
        {pendingTextFiles.map((file) => {
          const identity = `pending:${file.clientId}`;
          const isActive = activeEditor?.key === identity;
          return (
            <TextAttachmentChip
              key={identity}
              filename={file.name}
              widthClassName="w-40"
              isActive={isActive}
              listItem={{
                style: previewStyle(pendingEditAttachmentKey("text", file.clientId)),
                reorderIndex: getReorder(pendingEditAttachmentKey("text", file.clientId))?.index,
                leading:
                  getReorder(pendingEditAttachmentKey("text", file.clientId)) && !disabled ? (
                    <AttachmentReorderHandle
                      targetSelector="[data-attachment-reorder-index]"
                      {...getReorder(pendingEditAttachmentKey("text", file.clientId))!}
                    />
                  ) : undefined,
              }}
              onClick={() => {
                if (!onEditPendingTextFile) return;
                requestOpenEditor({
                  key: identity,
                  item: { filename: file.name, text: file.text },
                  onSave: (newText: string, newFilename: string) =>
                    onEditPendingTextFile(file.clientId, newText, newFilename),
                });
              }}
              actions={
                // lint: button-size-exempt - round overlay badge sized to the attachment chip corner, not the icon size scale
                <Button
                  type="button"
                  variant="secondary"
                  size="icon"
                  className="absolute right-0.5 top-0.5 h-5 w-5 rounded-full p-0"
                  disabled={disabled}
                  onClick={() => onRemovePendingTextFile?.(file.clientId)}
                  aria-label={t("chat.attachment.removeTextFile", { name: file.name })}
                >
                  <X className="h-3 w-3" />
                </Button>
              }
            />
          );
        })}
      </ul>
      {activeEditor && (
        <div className="mt-2">
          <InlineTextAttachmentEditorPanel
            item={activeEditor.item}
            onSave={activeEditor.onSave}
            onClose={closeActiveEditor}
            onDirtyChange={setDirty}
          />
        </div>
      )}
      <TextAttachmentDiscardDialog
        open={isDiscardDialogOpen}
        onOpenChange={setIsDiscardDialogOpen}
        onDiscard={confirmDiscard}
      />
    </>
  );
};

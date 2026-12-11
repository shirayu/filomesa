import { useCallback, useMemo } from "react";
import { useTranslation } from "react-i18next";
import { getAttachMaxReachedTitle } from "@/features/chat/attachments/attachMaxReachedTitle";
import { ComposerAttachMenu } from "@/features/chat/components/ComposerAttachMenu";
import type { ComposerAttachment } from "@/features/chat/hooks/useComposerAttachments.types";
import type { RenderableAttachmentPart, RenderableImagePart } from "@/types/chat";
import { DecisionPanel, type DecisionPanelAttachments } from "./DecisionPanel";
import type { DecisionAction } from "./useDecisionAction";

interface Params {
  decision: DecisionAction | undefined;
  orderedAttachments: readonly ComposerAttachment[];
  prepareSend: (content: string) => { attachmentParts: RenderableAttachmentPart[] };
  discardAll: () => void;
  onFilesSelected: (files: FileList) => void;
  onOpenMediaLibrary: () => void;
  isLoading: boolean;
  isAttachDisabled: boolean;
  imageAttachDisabled: boolean;
  isSettingLoading: boolean;
}

/**
 * Connects the Decision action to the composer attachment pipeline: only images are Decision inputs, so the
 * composer's own upload, limit and library handling is reused instead of a second image picker.
 */
export const useComposerDecisionBinding = ({
  decision,
  orderedAttachments,
  prepareSend,
  discardAll,
  onFilesSelected,
  onOpenMediaLibrary,
  isLoading,
  isAttachDisabled,
  imageAttachDisabled,
  isSettingLoading,
}: Params) => {
  const { t } = useTranslation();
  const attachments = useMemo<DecisionPanelAttachments>(
    () => ({
      imageCount: orderedAttachments.filter((item) => item.kind === "image" || item.kind === "existing").length,
      totalCount: orderedAttachments.length,
      hasUnsupportedAttachment: orderedAttachments.some((item) => item.kind === "audio" || item.kind === "text"),
    }),
    [orderedAttachments],
  );
  const run = useCallback(() => {
    if (!decision) return;
    // Unsupported attachments are never dropped silently: the run is refused until the user removes them.
    if (attachments.hasUnsupportedAttachment) return;
    const { attachmentParts } = prepareSend("");
    const imageParts = attachmentParts.filter((part): part is RenderableImagePart => part.type === "image");
    if (imageParts.length !== attachmentParts.length) return;
    void decision.run(imageParts, () => undefined);
  }, [decision, attachments.hasUnsupportedAttachment, prepareSend]);
  const clear = useCallback(() => {
    decision?.clearInputs();
    discardAll();
  }, [decision, discardAll]);
  const attachMenu = (
    <ComposerAttachMenu
      imagesOnly
      onFilesSelected={onFilesSelected}
      onOpenMediaLibrary={onOpenMediaLibrary}
      attachmentAction={{
        disabled: isLoading || isAttachDisabled,
        disabledTitle: getAttachMaxReachedTitle({ isAttachDisabled, imageAttachDisabled, isSettingLoading, t }),
        loading: isSettingLoading,
      }}
    />
  );
  const panel = decision ? (
    <DecisionPanel
      action={decision}
      attachMenu={attachMenu}
      attachments={{
        ...attachments,
        imageCount: attachments.imageCount + decision.reuseImageCount,
      }}
      onRun={run}
      onClear={clear}
    />
  ) : undefined;
  return { panel };
};

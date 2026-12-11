import { useCallback } from "react";
import { useTranslation } from "react-i18next";
import { useChatNotificationScope, useNotificationActions } from "@/hooks/useNotifications";
import type { AttachmentFileRejectionReason, AttachmentRejection, DropUnavailableReason } from "./attachmentIngestion";

const REJECTION_PRIORITY: readonly AttachmentFileRejectionReason[] = [
  "directory",
  "empty_file",
  "invalid_filename",
  "model_unsupported",
  "unsupported_type",
  "unsupported_audio_format",
  "invalid_encoding",
  "max_count",
  "file_size_limit",
  "total_size_limit",
];

/** Result shape accepted by reportIngestion; generic over the accepted-item type so both
 * image (File[]) and text (AttachedTextFile[]) ingestion results can share this feedback path. */
export interface IngestionFeedbackResult {
  accepted: { length: number };
  rejected: AttachmentRejection[];
}

const rejectionMessage = (t: ReturnType<typeof useTranslation>["t"], reason: AttachmentFileRejectionReason): string => {
  switch (reason) {
    case "directory":
      return t("chat.attachment.validation.directory");
    case "empty_file":
      return t("chat.attachment.validation.empty_file");
    case "invalid_filename":
      return t("chat.attachment.validation.invalid_filename");
    case "model_unsupported":
      return t("chat.attachment.validation.model_unsupported");
    case "unsupported_type":
      return t("chat.attachment.validation.unsupported_type");
    case "unsupported_audio_format":
      return t("chat.attachment.validation.unsupported_audio_format");
    case "invalid_encoding":
      return t("chat.attachment.validation.invalid_encoding");
    case "max_count":
      return t("chat.attachment.validation.max_count");
    case "file_size_limit":
      return t("chat.attachment.validation.file_size_limit");
    case "total_size_limit":
      return t("chat.attachment.validation.total_size_limit");
  }
};

const unavailableMessage = (t: ReturnType<typeof useTranslation>["t"], reason: DropUnavailableReason): string => {
  switch (reason) {
    case "model_unsupported":
      return t("chat.attachment.unavailable.model_unsupported");
    case "upload_in_progress":
      return t("chat.attachment.unavailable.upload_in_progress");
    case "saving":
      return t("chat.attachment.unavailable.saving");
    case "max_count":
      return t("chat.attachment.unavailable.max_count");
  }
};

export const useAttachmentIngestionFeedback = () => {
  const { t } = useTranslation();
  const { notify } = useNotificationActions();
  const notificationScope = useChatNotificationScope();

  const reportIngestion = useCallback(
    (result: IngestionFeedbackResult) => {
      if (result.rejected.length === 0) return;
      const reasonOrder = new Map(REJECTION_PRIORITY.map((reason, index) => [reason, index]));
      const details = [...result.rejected]
        .sort(
          (left, right) =>
            (reasonOrder.get(left.reason) ?? Number.POSITIVE_INFINITY) -
            (reasonOrder.get(right.reason) ?? Number.POSITIVE_INFINITY),
        )
        .map((rejection) =>
          t("chat.attachment.validation.itemDetail", {
            name: rejection.item.kind === "file" ? rejection.item.file.name : rejection.item.name,
            reason: rejectionMessage(t, rejection.reason),
          }),
        )
        .join("\n");
      if (result.accepted.length > 0) {
        notify({
          kind: "user-message",
          level: "warning",
          source: "chat",
          message: t("chat.attachment.validation.partialTitle", {
            accepted: result.accepted.length,
            rejected: result.rejected.length,
          }),
          details: { detail: details },
          ...(notificationScope ? { scope: notificationScope } : {}),
        });
        return;
      }
      notify({
        kind: "user-message",
        level: "error",
        source: "chat",
        message: t("chat.attachment.validation.rejectedTitle", { count: result.rejected.length }),
        details: { detail: details },
        ...(notificationScope ? { scope: notificationScope } : {}),
      });
    },
    [notificationScope, t, notify],
  );

  const reportUnavailable = useCallback(
    (reason: DropUnavailableReason) => {
      notify({
        kind: "user-message",
        level: "info",
        source: "chat",
        message: unavailableMessage(t, reason),
        ...(notificationScope ? { scope: notificationScope } : {}),
      });
    },
    [notificationScope, t, notify],
  );

  return { reportIngestion, reportUnavailable };
};

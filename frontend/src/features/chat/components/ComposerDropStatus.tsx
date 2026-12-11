import type { TFunction } from "i18next";
import { CircleSlash2, UploadCloud } from "lucide-react";
import type { DropUnavailableReason } from "@/features/chat/attachments/attachmentIngestion";
import { cn } from "@/lib/utils";

export interface ComposerDropStatusProps {
  isAvailable: boolean;
  unavailableReason?: DropUnavailableReason | null;
  t: TFunction;
}

const unavailableText = (reason: DropUnavailableReason | null | undefined, t: TFunction): string => {
  switch (reason) {
    case "model_unsupported":
      return t("chat.attachment.unavailable.model_unsupported");
    case "upload_in_progress":
      return t("chat.attachment.unavailable.upload_in_progress");
    case "saving":
      return t("chat.attachment.unavailable.saving");
    case "max_count":
      return t("chat.attachment.unavailable.max_count");
    case null:
    case undefined:
      return t("chat.attachment.dropUnavailable");
  }
};

export function ComposerDropStatus({ isAvailable, unavailableReason, t }: ComposerDropStatusProps) {
  return (
    <div
      className={cn(
        "mb-2 flex items-center gap-2 rounded-md border border-border border-dashed p-2 text-xs font-medium",
        isAvailable ? "border-amber-500 text-amber-700 dark:text-amber-300" : "border-destructive text-destructive",
      )}
      role="status"
    >
      {isAvailable ? (
        <>
          <UploadCloud className="size-4" />
          {t("chat.attachment.dragAndDropPrompt")}
        </>
      ) : (
        <>
          <CircleSlash2 className="size-4" />
          {unavailableText(unavailableReason, t)}
        </>
      )}
    </div>
  );
}

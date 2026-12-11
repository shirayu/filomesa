import { useTranslation } from "react-i18next";
import { MESSAGE_ROLE } from "@/types/api/contracts.gen";
import type { Message } from "@/types/chat";
import { resolveContextSelectionBadge } from "./contextSelectionBadge";

export const MessageContextSelectionBadge = ({ message, isVisible }: { message: Message; isVisible: boolean }) => {
  const { t } = useTranslation();
  if (!isVisible || message.role !== MESSAGE_ROLE.ASSISTANT) return null;

  const badge = resolveContextSelectionBadge(
    message.generation_request?.context_selection,
    message.generation_request?.chat_prompt_config,
  );
  if (!badge) return null;

  const currentOnly = badge.mode === "current_only";
  const label = currentOnly
    ? t("chat.messageDetails.contextSelection.currentOnlyLabel")
    : t("chat.messageDetails.contextSelection.lastNLabel", { count: badge.count });
  const text = currentOnly
    ? t("chat.messageDetails.contextSelection.currentOnly")
    : t("chat.messageDetails.contextSelection.lastN", { count: badge.count });

  return (
    <div className="mt-1 flex justify-end">
      <span
        role="status"
        data-testid="context-selection-badge"
        aria-label={label}
        className="inline-flex h-5 items-center rounded border border-border/60 bg-muted/40 px-1.5 text-[10px] text-muted-foreground"
      >
        {text}
      </span>
    </div>
  );
};

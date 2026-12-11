import { useTranslation } from "react-i18next";
import { HISTORY_MESSAGE_SELECTION } from "@/types/api/contracts.gen";
import type { Message } from "@/types/chat";

const isValidCount = (count: unknown): count is number =>
  typeof count === "number" && Number.isSafeInteger(count) && count >= 0;

export const MessageContextSelectionDetails = ({ message }: { message: Message }) => {
  const { t } = useTranslation();
  const selection = message.generation_request?.context_selection;
  if (!selection) return null;

  const historyMessageCount = message.generation_request?.chat_prompt_config?.history_message_count;
  const settingLabel =
    historyMessageCount === undefined || historyMessageCount === null
      ? t("chat.messageDetails.contextSelection.setting.noLimit")
      : historyMessageCount === 0
        ? t("chat.messageDetails.contextSelection.setting.currentOnly")
        : t("chat.messageDetails.contextSelection.setting.lastN", { count: historyMessageCount });
  const selectionRule = message.generation_request?.chat_prompt_config?.history_message_selection;
  const selectionRuleLabel =
    selectionRule === HISTORY_MESSAGE_SELECTION.COMPLETED_USER_ASSISTANT_PAIRS
      ? t("chat.messageDetails.contextSelection.selectionRule.completedPairs")
      : null;
  const actualCount = selection.selected_message_count;
  const countLabel = isValidCount(actualCount)
    ? t("chat.messageDetails.contextSelection.count", { count: actualCount })
    : t("chat.messageDetails.contextSelection.unknownCount");

  return (
    <section aria-label={t("chat.messageDetails.contextSelection.title")}>
      <h3 className="text-[10px] font-semibold text-muted-foreground uppercase tracking-wider mb-1 pt-2 border-t border-border">
        {t("chat.messageDetails.contextSelection.title")}
      </h3>
      <dl className="grid grid-cols-[100px_1fr] gap-x-2 text-xs space-y-1">
        <dt className="font-medium">{t("chat.messageDetails.contextSelection.historyLimitLabel")}:</dt>
        <dd className="text-muted-foreground">{settingLabel}</dd>
        {selectionRuleLabel ? (
          <>
            <dt className="font-medium">{t("chat.messageDetails.contextSelection.selectionRuleLabel")}:</dt>
            <dd className="text-muted-foreground">{selectionRuleLabel}</dd>
          </>
        ) : null}
        <dt className="font-medium">{t("chat.messageDetails.contextSelection.countLabel")}:</dt>
        <dd className="text-muted-foreground">{countLabel}</dd>
      </dl>
    </section>
  );
};

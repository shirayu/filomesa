import { useTranslation } from "react-i18next";
import type { Message } from "@/types/chat";
import { formatNumber } from "@/utils/formatNumber";
import { GENERATION_OUTCOME, resolveGenerationOutcome } from "../generationOutcome";
import { GenerationFailureRows } from "./GenerationFailureRows";

interface MessageMetadataTableProps {
  message: Message;
  roleLabel: string;
  formatDisplay: (value: string) => string;
  hierarchyInfo: {
    siblingCount: number;
    childrenCount: number;
  };
}

/**
 * Renders static metadata such as role, model, timestamps, token usage, and hierarchy.
 */
export const MessageMetadataTable = ({
  message,
  roleLabel,
  formatDisplay,
  hierarchyInfo,
}: MessageMetadataTableProps) => {
  const { t } = useTranslation();
  const hasMetadata = message.generation_request?.model != null;
  const failure = message.generation_result?.failure;
  const isAborted = resolveGenerationOutcome(message) === GENERATION_OUTCOME.INTERRUPTED;
  const formatTokenMetric = (value: number | null | undefined) => {
    if (value !== undefined && value !== null) return value.toLocaleString();
    return isAborted ? t("chat.messageDetails.unavailableAborted") : "-";
  };

  return (
    <>
      <div className="text-[10px] font-semibold text-muted-foreground uppercase tracking-wider mb-1">
        {t("chat.messageDetails.basicInfo")}
      </div>
      <div className="grid grid-cols-[100px_1fr] gap-x-2 text-xs space-y-1">
        <span className="font-medium">{t("chat.messageDetails.role")}:</span>
        <span className="text-muted-foreground">{roleLabel}</span>

        {hasMetadata && (
          <>
            <span className="font-medium">{t("chat.messageDetails.model")}:</span>
            <span className="text-muted-foreground">{message.generation_request?.model}</span>
          </>
        )}

        <span className="font-medium">{t("chat.messageDetails.finishReason")}:</span>
        <span className="text-muted-foreground">{message.generation_result?.finish_reason || "-"}</span>

        {failure && <GenerationFailureRows failure={failure} />}

        <span className="font-medium">{t("chat.messageDetails.timestamp")}:</span>
        <span className="text-muted-foreground">{formatDisplay(message.created_at || new Date().toISOString())}</span>

        <span className="font-medium">{t("chat.messageDetails.streaming")}:</span>
        <span className="text-muted-foreground">
          {message.isStreaming ? t("chat.messageDetails.yes") : t("chat.messageDetails.no")}
        </span>
      </div>

      <div className="text-[10px] font-semibold text-muted-foreground uppercase tracking-wider mb-1 pt-2 border-t border-border">
        {t("chat.messageDetails.tokenUsage")}
      </div>
      <div className="grid grid-cols-[100px_1fr] gap-x-2 text-xs space-y-1">
        <span className="font-medium">{t("chat.messageDetails.tokens")}:</span>
        <span className="text-muted-foreground">
          {formatTokenMetric(message.generation_result?.token_usage?.total_tokens)}
        </span>

        <span className="font-medium">{t("chat.messageDetails.promptTokens")}:</span>
        <span className="text-muted-foreground">
          {formatTokenMetric(message.generation_result?.token_usage?.prompt_tokens)}
        </span>

        <span className="font-medium">{t("chat.messageDetails.completionTokens")}:</span>
        <span className="text-muted-foreground">
          {formatTokenMetric(message.generation_result?.token_usage?.completion_tokens)}
        </span>

        <span className="font-medium">{t("chat.messageDetails.promptLength")}:</span>
        <span className="text-muted-foreground">{formatTokenMetric(message.generation_request?.prompt_length)}</span>

        <span className="font-medium">{t("chat.messageDetails.prefixLength")}:</span>
        <span className="text-muted-foreground">{formatTokenMetric(message.generation_request?.prefix_length)}</span>
      </div>

      <div className="text-[10px] font-semibold text-muted-foreground uppercase tracking-wider mb-1 pt-2 border-t border-border">
        {t("chat.messageDetails.hierarchy")}
      </div>
      <div className="grid grid-cols-[100px_1fr] gap-x-2 text-xs space-y-1">
        <span className="font-medium">{t("chat.messageDetails.parentMessageId")}:</span>
        <span className="text-muted-foreground font-mono text-[10px] break-all">
          {message.parent_chat_message_id || t("chat.messageDetails.none")}
        </span>

        <span className="font-medium">{t("chat.messageDetails.siblingCount")}:</span>
        <span className="text-muted-foreground">
          {formatNumber(hierarchyInfo.siblingCount)}{" "}
          {hierarchyInfo.siblingCount > 0 && t("chat.messageDetails.siblingCountIncludingSelf")}
        </span>

        <span className="font-medium">{t("chat.messageDetails.childrenCount")}:</span>
        <span className="text-muted-foreground">{formatNumber(hierarchyInfo.childrenCount)}</span>
      </div>
    </>
  );
};

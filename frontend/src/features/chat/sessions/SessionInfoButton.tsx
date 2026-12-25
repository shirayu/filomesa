import { Info } from "lucide-react";
import { useTranslation } from "react-i18next";
import { Button } from "@/components/ui/button";
import { Popover, PopoverCloseButton, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { useDateTime } from "@/lib/datetime";
import type { Message } from "@/types/chat";
import type { SessionId } from "@/types/semantic-types.gen";
import { GenerationFailureRows } from "../messages/details/GenerationFailureRows";
import { SessionStatistics, type SessionVersions } from "./SessionStatistics";
import { summarizeSessionFailures } from "./sessionFailures";

interface SessionInfoProps {
  sessionId: SessionId;
  versions: SessionVersions;
  /** Every message of the session, not only the visible branch. */
  messages: readonly Message[];
}

const SessionInfoContent = ({ sessionId, versions, messages }: SessionInfoProps) => {
  const { t } = useTranslation();
  const { formatDisplay } = useDateTime();
  const { count, latest } = summarizeSessionFailures(messages);

  return (
    <div className="space-y-2" data-testid="session-info-content">
      <h2 className="pr-8 text-sm font-semibold">{t("chat.sessionInfo.title")}</h2>
      <div className="grid grid-cols-[100px_1fr] gap-x-2 gap-y-1 text-xs">
        <span className="font-medium">{t("chat.sessionInfo.failedAnswers")}:</span>
        <span className="text-muted-foreground" data-testid="session-info-failure-count">
          {count}
        </span>
      </div>
      <SessionStatistics sessionId={sessionId} versions={versions} messages={messages} />
      {latest && (
        <section className="space-y-1 border-t border-border pt-2">
          <h3 className="text-xs font-semibold text-muted-foreground">{t("chat.sessionInfo.latestFailure")}</h3>
          <div className="grid grid-cols-[100px_1fr] gap-x-2 gap-y-1 text-xs">
            <GenerationFailureRows failure={latest.failure} />
            {latest.createdAt && (
              <>
                <span className="font-medium">{t("chat.messageDetails.timestamp")}:</span>
                <span className="text-muted-foreground">{formatDisplay(latest.createdAt)}</span>
              </>
            )}
          </div>
        </section>
      )}
    </div>
  );
};

/** Header entry to information about the whole session; the content exists only while the popover is open. */
export const SessionInfoButton = (props: SessionInfoProps) => {
  const { t } = useTranslation();
  const title = t("chat.sessionInfo.title");

  return (
    <Popover>
      <PopoverTrigger asChild>
        <Button
          type="button"
          variant="ghost"
          size="icon-sm"
          className="touch-target shrink-0"
          aria-label={title}
          title={title}
          data-testid="session-info-trigger"
        >
          <Info className="h-4 w-4" />
        </Button>
      </PopoverTrigger>
      <PopoverContent
        align="end"
        aria-label={title}
        className="max-h-[min(32rem,var(--radix-popover-content-available-height,32rem))] w-96 max-w-[calc(100vw-2rem)] overflow-y-auto"
      >
        <PopoverCloseButton closeLabel={t("common.actions.close")} />
        <SessionInfoContent {...props} />
      </PopoverContent>
    </Popover>
  );
};

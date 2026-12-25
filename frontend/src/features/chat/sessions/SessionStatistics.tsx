import { useTranslation } from "react-i18next";
import { CACHE_KEYS } from "@/constants/cache";
import { useApiQuery } from "@/hooks/api/useApiQuery";
import { MESSAGE_ROLE } from "@/types/api/contracts.gen";
import type { ChatSessionStatisticsResponse } from "@/types/api/types.gen";
import type { Message } from "@/types/chat";
import type { SessionId, SessionRevision, SettlementGeneration } from "@/types/semantic-types.gen";
import { formatNumber } from "@/utils/formatNumber";
import { chatSessionService } from "./chatSessionService";

/** The canonical versions of a session this tab currently knows about. */
export interface SessionVersions {
  readonly historyRevision: SessionRevision | undefined;
  readonly settlementGeneration: SettlementGeneration | undefined;
  /** Advances on another tab's change even while that change is not yet applied to the message list. */
  readonly metadataRevision: SessionRevision | undefined;
}

/** Changes whenever the server-side totals may have changed, and stays put while an answer is streaming. */
const contentVersion = (versions: SessionVersions, messages: readonly Message[]): string =>
  JSON.stringify([
    versions.historyRevision,
    versions.settlementGeneration,
    versions.metadataRevision,
    messages
      .filter((message) => message.role === MESSAGE_ROLE.ASSISTANT && !message.isStreaming)
      .map((message) => [message.id, message.generation_result?.finish_reason]),
  ]);

const EMPTY_VALUE = "\u2014";

const formatCount = (value: number | null): string => (value === null ? EMPTY_VALUE : formatNumber(value));

const formatDurationMs = (value: number | null, unit: "second" | "millisecond"): string =>
  value === null
    ? EMPTY_VALUE
    : new Intl.NumberFormat("en", { style: "unit", unit, maximumFractionDigits: 1 }).format(
        unit === "second" ? value / 1000 : value,
      );

const StatisticsRows = ({ statistics }: { statistics: ChatSessionStatisticsResponse }) => {
  const { t } = useTranslation();
  const rows = [
    ["answers", t("chat.sessionInfo.statistics.answers"), formatCount(statistics.generation_count)],
    ["stoppedAnswers", t("chat.sessionInfo.statistics.stoppedAnswers"), formatCount(statistics.aborted_count)],
    ["inputTokens", t("chat.sessionInfo.statistics.inputTokens"), formatCount(statistics.prompt_tokens)],
    ["outputTokens", t("chat.sessionInfo.statistics.outputTokens"), formatCount(statistics.completion_tokens)],
    ["totalTokens", t("chat.sessionInfo.statistics.totalTokens"), formatCount(statistics.total_tokens)],
    [
      "answersWithoutTokenTotal",
      t("chat.sessionInfo.statistics.answersWithoutTokenTotal"),
      formatCount(statistics.missing_total_tokens_count),
    ],
    [
      "generationTime",
      t("chat.sessionInfo.statistics.generationTime"),
      formatDurationMs(statistics.total_duration_ms, "second"),
    ],
    [
      "averageTimeToFirstToken",
      t("chat.sessionInfo.statistics.averageTimeToFirstToken"),
      formatDurationMs(statistics.average_time_to_first_token_ms, "millisecond"),
    ],
  ] as const;

  return (
    <dl className="grid grid-cols-[minmax(0,1fr)_auto] gap-x-2 gap-y-1 text-xs">
      {rows.map(([key, label, value]) => (
        <div key={key} className="contents">
          <dt className="font-medium">{label}</dt>
          <dd className="text-right text-muted-foreground" data-testid={`session-statistics-${key}`}>
            {value}
          </dd>
        </div>
      ))}
    </dl>
  );
};

interface SessionStatisticsProps {
  sessionId: SessionId;
  versions: SessionVersions;
  messages: readonly Message[];
}

/** Server-computed totals; mounting this component is what starts the request. */
export const SessionStatistics = ({ sessionId, versions, messages }: SessionStatisticsProps) => {
  const { t } = useTranslation();
  // A version of its own per content state: a late response for an older state lands in an unobserved entry.
  const query = useApiQuery<ChatSessionStatisticsResponse>({
    failurePolicy: { kind: "handled" },
    authRecoveryPolicy: { mode: "authenticated-only" },
    queryKey: CACHE_KEYS.CHAT_SESSION_STATISTICS(sessionId, contentVersion(versions, messages)),
    queryFn: (signal) => chatSessionService.getSessionStatistics(sessionId, signal),
    gcTime: 0,
  });

  return (
    <section className="space-y-1 border-t border-border pt-2">
      <h3 className="text-xs font-semibold text-muted-foreground">{t("chat.sessionInfo.statistics.title")}</h3>
      {query.data ? (
        <StatisticsRows statistics={query.data} />
      ) : (
        <p className="text-xs text-muted-foreground" role={query.isError ? "alert" : "status"}>
          {query.isError ? t("chat.sessionInfo.statistics.loadError") : t("common.states.loading")}
        </p>
      )}
    </section>
  );
};

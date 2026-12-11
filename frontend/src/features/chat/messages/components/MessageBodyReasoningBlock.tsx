import { Copy, Loader2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Markdown } from "@/components/ui/markdown";
import { CHAT_PERSISTENT_LAYOUT } from "@/features/chat/components/layout/chat-layout-tokens";
import { cn } from "@/lib/utils";

// lint: primitive-type-exempt - client-side UI identifier
export const ReasoningBlock = ({
  reasoningText,
  reasoningRegionId,
  isExpanded,
  onExpandedChange,
  showSpinner,
  isStreaming,
  onCopy,
  t,
}: {
  reasoningText: string;
  reasoningRegionId: string | undefined;
  isExpanded: boolean;
  onExpandedChange: (isExpanded: boolean) => void;
  showSpinner: boolean;
  isStreaming: boolean | undefined;
  onCopy: (content: string) => void;
  t: (key: string) => string;
}) => (
  <div className={cn("mt-2 rounded px-3 py-2", isExpanded && "bg-muted")}>
    <div className={cn(CHAT_PERSISTENT_LAYOUT.reasoningHeader, !isExpanded && "bg-transparent")}>
      <button
        type="button"
        className="flex min-w-0 flex-1 items-center gap-1 text-left"
        aria-expanded={isExpanded}
        aria-controls={reasoningRegionId}
        onClick={() => {
          onExpandedChange(!isExpanded);
        }}
      >
        <span className={cn("transition-transform duration-200", isExpanded && "rotate-90")}>▶</span>
        {t("chat.reasoning.title")}
        {showSpinner && (
          <Loader2 data-testid="reasoning-spinner" className="h-3 w-3 text-amber-700 align-middle animate-spin" />
        )}
      </button>
      <Button
        variant="ghost"
        size="sm"
        className="h-6 px-2 text-xs"
        onClick={() => {
          onCopy(reasoningText);
        }}
        aria-label={t("chat.actions.copy")}
        title={t("chat.actions.copy")}
      >
        <Copy className="h-3 w-3" />
      </Button>
    </div>
    {isExpanded && (
      <section id={reasoningRegionId} className="mt-2 text-sm" aria-label={t("chat.reasoning.title")}>
        <Markdown isStreaming={isStreaming}>{reasoningText}</Markdown>
      </section>
    )}
  </div>
);

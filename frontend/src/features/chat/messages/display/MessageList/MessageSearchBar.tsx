import { ChevronDown, ChevronUp, X } from "lucide-react";
import { type KeyboardEvent, useEffect, useRef } from "react";
import { useTranslation } from "react-i18next";
import { Button } from "@/components/ui/button";
import { ClearableSearchInput } from "@/components/ui/clearable-search-input";
import { cn } from "@/lib/utils";

type MessageSearchBarProps = {
  isOpen: boolean;
  queryState: {
    value: string;
    onChange: (query: string) => void;
  };
  matchState: {
    count: number;
    activeIndex: number;
  };
  focusRequestKey: number;
  onNext: () => void;
  onPrevious: () => void;
  onClose: () => void;
};

export const MessageSearchBar = ({
  isOpen,
  queryState,
  matchState,
  focusRequestKey,
  onNext,
  onPrevious,
  onClose,
}: MessageSearchBarProps) => {
  const { t } = useTranslation();
  const inputRef = useRef<HTMLInputElement>(null);
  const { value: query, onChange: onQueryChange } = queryState;
  const { count: matchCount, activeIndex: activeMatchIndex } = matchState;
  const hasNoMatches = query.trim().length > 0 && matchCount === 0;

  useEffect(() => {
    if (!isOpen || focusRequestKey < 0) return;
    inputRef.current?.focus();
    inputRef.current?.select();
  }, [focusRequestKey, isOpen]);

  if (!isOpen) return null;

  const handleKeyDown = (event: KeyboardEvent<HTMLInputElement>) => {
    if (event.key === "Escape") {
      event.preventDefault();
      onClose();
      return;
    }
    if (event.key === "Enter") {
      event.preventDefault();
      if (event.shiftKey) onPrevious();
      else onNext();
    }
  };

  const matchLabel = hasNoMatches
    ? t("chat.messageSearch.noMatches")
    : matchCount > 0
      ? t("chat.messageSearch.matchCount", { current: activeMatchIndex + 1, total: matchCount })
      : "";

  return (
    <div
      className="absolute right-3 top-3 z-30 flex max-w-[calc(100%-1.5rem)] items-center gap-1 rounded-md border border-border bg-background/95 p-1.5 shadow-lg backdrop-blur"
      data-testid="message-search-bar"
    >
      <ClearableSearchInput
        ref={inputRef}
        value={query}
        onValueChange={onQueryChange}
        onKeyDown={handleKeyDown}
        placeholder={t("chat.messageSearch.placeholder")}
        aria-label={t("chat.messageSearch.inputLabel")}
        aria-invalid={hasNoMatches}
        className={cn("h-8 w-52", hasNoMatches && "border-destructive focus-visible:border-destructive")}
        data-testid="message-search-input"
      />
      <span
        className={cn(
          "min-w-20 whitespace-nowrap px-1 text-center text-xs text-muted-foreground",
          hasNoMatches && "text-destructive",
        )}
        aria-live="polite"
        data-testid="message-search-count"
      >
        {matchLabel}
      </span>
      <Button
        type="button"
        variant="ghost"
        size="icon-sm"
        onClick={onPrevious}
        disabled={matchCount === 0}
        aria-label={t("chat.messageSearch.previous")}
        title={t("chat.messageSearch.previous")}
      >
        <ChevronUp />
      </Button>
      <Button
        type="button"
        variant="ghost"
        size="icon-sm"
        onClick={onNext}
        disabled={matchCount === 0}
        aria-label={t("chat.messageSearch.next")}
        title={t("chat.messageSearch.next")}
      >
        <ChevronDown />
      </Button>
      <Button
        type="button"
        variant="ghost"
        size="icon-sm"
        onClick={onClose}
        aria-label={t("chat.messageSearch.close")}
        title={t("chat.messageSearch.close")}
      >
        <X />
      </Button>
    </div>
  );
};

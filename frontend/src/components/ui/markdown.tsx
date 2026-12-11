import { lazy, Suspense } from "react";
import { cn } from "@/lib/utils";
import { highlightText } from "@/utils/highlight";
import type { MarkdownProps } from "./markdown-renderer";

const MarkdownRenderer = lazy(() => import("./markdown-renderer"));

export const Markdown = ({
  children,
  className,
  isStreaming,
  highlightQuery,
  highlightActiveMatchStart,
}: MarkdownProps) => {
  return (
    <Suspense
      fallback={
        <div className={cn("text-body whitespace-pre-wrap break-all", className)}>
          {highlightQuery
            ? highlightText(children, highlightQuery, {
                exactQuery: true,
                activeMatchStart: highlightActiveMatchStart,
              })
            : children}
        </div>
      }
    >
      <div className={cn("text-body break-words min-w-0", className)}>
        <MarkdownRenderer
          isStreaming={isStreaming}
          highlightQuery={highlightQuery}
          highlightActiveMatchStart={highlightActiveMatchStart}
        >
          {children}
        </MarkdownRenderer>
      </div>
    </Suspense>
  );
};

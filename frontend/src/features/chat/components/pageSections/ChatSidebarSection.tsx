import { lazy, memo, Suspense } from "react";
import type { ParametersPanelProps } from "@/features/chat/parameters";
import { cn } from "@/lib/utils";

const ParametersPanel = lazy(() =>
  import("@/features/chat/parameters").then((m) => ({
    default: m.ParametersPanel,
  })),
);

export type ChatSidebarSectionProps = ParametersPanelProps;

export const ChatSidebarSection = memo(({ className, ...rest }: ChatSidebarSectionProps) => {
  return (
    <Suspense fallback={<div className={cn("h-full animate-pulse bg-muted/50", className)} />}>
      <ParametersPanel {...rest} className={cn("h-full", className)} />
    </Suspense>
  );
});

ChatSidebarSection.displayName = "ChatSidebarSection";

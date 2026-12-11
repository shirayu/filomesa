export const CHAT_PERSISTENT_LAYOUT = {
  messageHeader:
    "flex items-center justify-between mb-1 sticky top-0 z-10 -mx-2 md:-mx-3 px-2 md:px-3 py-1 rounded-t-lg",
  reasoningHeader:
    "sticky top-7 z-[5] flex items-center gap-2 rounded-t bg-muted/90 py-1 text-xs font-medium text-muted-foreground backdrop-blur-sm",
  modelSelectGroupHeader:
    "sticky top-0 mt-1 flex w-full cursor-pointer items-center gap-1 border-y border-border bg-muted px-2 py-1.5 text-left text-sm font-semibold tracking-wide text-foreground first:mt-0 hover:bg-muted/80",
  modelSelectStickyGroupHeader: "absolute left-1 right-1 top-0 z-20 bg-muted shadow-sm",
} as const;

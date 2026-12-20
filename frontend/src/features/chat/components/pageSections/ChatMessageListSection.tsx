import { type ComponentProps, memo } from "react";
import { PageState } from "@/components/layout/body";
import { MessageList } from "@/features/chat/messages";
import { ComposerStructuredOutputProvider } from "@/features/chat/messages/continueAvailability";
import { cn } from "@/lib/utils";

export interface ChatMessageListSwitchIndicator {
  /**
   * Set only once the wait has actually been perceptible (see `useSwitchIndicatorVisible`).
   * `undefined` renders the opaque safety board without text, since most session switches resolve
   * before any wait is worth naming.
   */
  label?: string;
}

export interface ChatMessageListSectionProps extends ComponentProps<typeof MessageList> {
  isTempMode: boolean;
  /** The composer asks for JSON output, so continue is unavailable on every message. */
  structuredOutputActive: boolean;
  className?: string;
  /**
   * Set while a session switch's history has not yet applied to the visible tree. Renders an
   * opaque overlay over the message area only, so the layout/composer stay mounted and the
   * previous session's messages are never visible underneath. The overlay's presence is a safety
   * gate and must not be gated further by how long the switch has taken; only its `label` text is.
   */
  switchIndicator?: ChatMessageListSwitchIndicator;
}

export const ChatMessageListSection = memo(
  ({ isTempMode, structuredOutputActive, className, switchIndicator, ...rest }: ChatMessageListSectionProps) => {
    return (
      <div className={cn("relative flex min-h-0 flex-1 flex-col", isTempMode ? "bg-gray-200" : undefined, className)}>
        <ComposerStructuredOutputProvider active={structuredOutputActive}>
          <MessageList {...rest} view={{ ...rest.view, className: "flex-1" }} />
        </ComposerStructuredOutputProvider>
        {rest.presentation?.providerFailure ? (
          <div
            role="alert"
            data-testid="chat-provider-failure"
            className="max-h-36 shrink-0 overflow-y-auto border-t border-destructive/30 bg-destructive/5 px-4 py-2 text-sm"
          >
            <p className="font-medium">{rest.presentation.providerFailure.summary}</p>
            <p className="mt-1 break-words font-mono text-xs">{rest.presentation.providerFailure.detail}</p>
            {rest.presentation.providerFailure.context ? (
              <pre className="mt-1 whitespace-pre-wrap break-words font-mono text-xs">
                {JSON.stringify(rest.presentation.providerFailure.context, null, 2)}
              </pre>
            ) : null}
          </div>
        ) : null}
        {switchIndicator && (
          <PageState variant="loading" className="absolute inset-0 z-10 bg-background">
            {switchIndicator.label}
          </PageState>
        )}
      </div>
    );
  },
);

ChatMessageListSection.displayName = "ChatMessageListSection";

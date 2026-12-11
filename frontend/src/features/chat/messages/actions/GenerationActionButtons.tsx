import { ArrowRightFromLine, Loader2, RefreshCw, Send } from "lucide-react";
import type { MessageId } from "@/types/semantic-types.gen";
import type { ContinueMessageCommand } from "../editing";
import { ActionButton } from "./ActionButton";

interface RegenerateButtonProps {
  isRegenerating: boolean;
  hasMessageId: boolean;
  onRegenerate: (messageId: MessageId) => void | Promise<void>;
  t: (key: string) => string;
  isLoading: boolean;
  onAction: (handler?: (messageId: MessageId) => void | Promise<void>) => void;
  availability: { disabled: boolean; reason?: string };
}

export const RegenerateButton = ({
  isRegenerating,
  hasMessageId,
  onRegenerate,
  t,
  isLoading,
  onAction,
  availability,
}: RegenerateButtonProps) => {
  const label = isRegenerating ? t("chat.actions.regenerating") : t("chat.actions.regenerate");
  const icon = isRegenerating ? (
    <Loader2 className="h-3 w-3 animate-spin" />
  ) : (
    <RefreshCw className={`h-3 w-3 ${isLoading ? "opacity-50" : ""}`} />
  );

  return (
    <ActionButton
      onClick={() => onAction(onRegenerate)}
      disabled={availability.disabled || isRegenerating || !hasMessageId}
      ariaLabel={label}
      title={availability.reason ?? label}
      icon={icon}
      alwaysVisibleOnCoarse
    />
  );
};

interface ContinueButtonProps {
  hasMessageId: boolean;
  onContinue: (command: ContinueMessageCommand) => void | Promise<void>;
  t: (key: string) => string;
  isLoading: boolean;
  messageId: MessageId | null | undefined;
  availability: { disabled: boolean; reason?: string };
}

export const ContinueButton = ({
  hasMessageId,
  onContinue,
  t,
  isLoading,
  messageId,
  availability,
}: ContinueButtonProps) => {
  const icon = <ArrowRightFromLine className={`h-3 w-3 ${isLoading ? "opacity-50" : ""}`} />;

  return (
    <ActionButton
      onClick={() => {
        if (!messageId) return;
        void Promise.resolve(onContinue({ messageId, signal: new AbortController().signal })).catch(() => undefined);
      }}
      disabled={availability.disabled || !hasMessageId}
      ariaLabel={t("chat.actions.continue")}
      title={availability.reason ?? t("chat.actions.continue")}
      icon={icon}
    />
  );
};

interface ResendButtonProps {
  isResending: boolean;
  hasMessageId: boolean;
  onResend: (messageId: MessageId) => void | Promise<void>;
  t: (key: string) => string;
  isLoading: boolean;
  onAction: (handler?: (messageId: MessageId) => void | Promise<void>) => void;
  availability: { disabled: boolean; reason?: string };
}

export const ResendButton = ({
  isResending,
  hasMessageId,
  onResend,
  t,
  isLoading,
  onAction,
  availability,
}: ResendButtonProps) => {
  const label = isResending ? t("chat.actions.resending") : t("chat.actions.resend");
  const icon = isResending ? (
    <Loader2 className="h-3 w-3 animate-spin" />
  ) : (
    <Send className={`h-3 w-3 ${isLoading ? "opacity-50" : ""}`} />
  );

  return (
    <ActionButton
      onClick={() => onAction(onResend)}
      disabled={availability.disabled || isResending || !hasMessageId}
      ariaLabel={label}
      title={availability.reason ?? label}
      icon={icon}
      alwaysVisibleOnCoarse
    />
  );
};

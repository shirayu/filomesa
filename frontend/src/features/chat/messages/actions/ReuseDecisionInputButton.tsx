import { Pencil } from "lucide-react";
import { useTranslation } from "react-i18next";
import { Button } from "@/components/ui/button";
import type { Message } from "@/types/chat";

/** Dedicated reuse of a Decision request; it reopens the captured input for editing and never resubmits it. */
export const ReuseDecisionInputButton = ({
  message,
  onReuse,
  disabled,
  reason,
}: {
  message: Message;
  onReuse?: (message: Message) => void;
  disabled: boolean;
  reason?: string;
}) => {
  const { t } = useTranslation();
  if (!message.parts.some((part) => part.type === "decision_input") || !onReuse) return null;
  return (
    <Button
      variant="ghost"
      size="icon-sm"
      className="contextual-action touch-target contextual-action-coarse rounded-none"
      disabled={disabled || !message.id}
      aria-label={t("chat.decision.reuse")}
      title={reason ?? t("chat.decision.reuse")}
      onClick={() => onReuse(message)}
    >
      <Pencil className="h-3 w-3" />
    </Button>
  );
};

import { MessageSquarePlus } from "lucide-react";
import { IntentAlertDialog } from "@/components/ui/intent-alert-dialog";
import { COMPOSER_KIND } from "@/features/chat/decision/chatModelChoice";
import type { ChatHeaderKindSwitchProps } from "./ChatHeaderModelSelector.types";

/** Confirms leaving a conversation that already has content before the other kind of model is used. */
export const ConversationKindSwitchDialog = ({
  kindSwitch,
  t,
}: {
  kindSwitch: ChatHeaderKindSwitchProps | undefined;
  t: (key: string) => string;
}) => {
  const pending = kindSwitch?.pending ?? null;
  return (
    <IntentAlertDialog
      state={{ open: pending !== null, onOpenChange: (open) => !open && kindSwitch?.onCancel() }}
      content={{
        intent: "info",
        icon: MessageSquarePlus,
        title: t("chat.models.kindSwitch.title"),
        description:
          pending?.targetKind === COMPOSER_KIND.DECISION
            ? t("chat.models.kindSwitch.toDecision")
            : t("chat.models.kindSwitch.toChat"),
        cancelLabel: t("chat.models.kindSwitch.cancel"),
      }}
      actions={{
        primary: {
          label: t("chat.models.kindSwitch.confirm"),
          onClick: () => kindSwitch?.onConfirm(),
          variant: "default",
        },
      }}
    />
  );
};

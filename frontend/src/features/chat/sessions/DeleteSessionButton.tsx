import { useTranslation } from "react-i18next";
import { DeleteTriggerButton } from "@/components/ui/delete-trigger-button";

interface DeleteSessionButtonProps {
  onDelete: () => void;
  size?: "default" | "sm" | "lg" | "icon";
  className?: string;
  iconClassName?: string;
  persistedMutationUnavailableReason?: string;
}

export const DeleteSessionButton = ({
  onDelete,
  size = "icon",
  className,
  iconClassName,
  persistedMutationUnavailableReason,
}: DeleteSessionButtonProps) => {
  const { t } = useTranslation();

  return (
    <DeleteTriggerButton
      size={size}
      className={className}
      iconClassName={iconClassName}
      onClick={(e) => {
        e.stopPropagation();
        if (persistedMutationUnavailableReason) return;
        onDelete();
      }}
      disabled={Boolean(persistedMutationUnavailableReason)}
      data-testid="chat-session-delete-button"
      aria-label={t("chat.sessions.deleteSession")}
      title={persistedMutationUnavailableReason ?? t("chat.sessions.deleteSession")}
    />
  );
};

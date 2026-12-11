import { Trash2 } from "lucide-react";
import { useTranslation } from "react-i18next";
import { IntentAlertDialog } from "@/components/ui/intent-alert-dialog";
import { useDeleteChatSession } from "@/features/chat/sessions/useChatSessionQueries";
import { useApiErrorHandler } from "@/hooks/api/useApiErrorHandler";
import type { SessionId } from "@/types/semantic-types.gen";
import type { SessionDepartureCommand } from "./sessionDeparture";
import { useOptionalSessionDepartureManager } from "./sessionDepartureManager";

interface DeleteSessionDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  sessionId: SessionId | null;
  departureCommand?: SessionDepartureCommand;
  persistedMutationUnavailableReason?: string;
}

export const DeleteSessionDialog = ({
  open,
  onOpenChange,
  sessionId,
  departureCommand,
  persistedMutationUnavailableReason,
}: DeleteSessionDialogProps) => {
  const { t } = useTranslation();
  const deleteSessionMutation = useDeleteChatSession();
  const { handleSuccess, handleError } = useApiErrorHandler("chat");
  const managerCommand = useOptionalSessionDepartureManager()?.command;

  const handleDelete = () => {
    if (!sessionId || persistedMutationUnavailableReason) return;

    deleteSessionMutation.mutate(sessionId, {
      onSuccess: () => {
        (departureCommand ?? managerCommand)?.(sessionId, "session-gone");
        handleSuccess(t("chat.sessions.deleteSuccess"));
        onOpenChange(false);
      },
      onError: (error) => {
        handleError(error, t("chat.sessions.deleteError"));
      },
    });
  };

  if (!sessionId) {
    return null;
  }

  return (
    <IntentAlertDialog
      state={{
        open: open,
        onOpenChange: onOpenChange,
      }}
      content={{
        intent: "destructive",
        icon: Trash2,
        title: t("chat.sessions.delete.title"),
        description: (
          <div className="space-y-2">
            <p>{t("chat.sessions.delete.message")}</p>
            {persistedMutationUnavailableReason ? <p>{persistedMutationUnavailableReason}</p> : null}
          </div>
        ),
        cancelLabel: t("chat.sessions.delete.cancel"),
      }}
      actions={{
        primary: {
          label: t("chat.sessions.delete.confirm"),
          loadingLabel: t("common.states.deleting"),
          loading: deleteSessionMutation.isPending,
          disabled: Boolean(persistedMutationUnavailableReason),
          variant: "destructive",
          icon: Trash2,
          onClick: handleDelete,
        },
      }}
    />
  );
};

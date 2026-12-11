import { Trash2 } from "lucide-react";
import { useTranslation } from "react-i18next";
import { IntentAlertDialog } from "@/components/ui/intent-alert-dialog";
import { useDeleteChatSession } from "@/features/chat/sessions/useChatSessionQueries";
import { useApiErrorHandler } from "@/hooks/api/useApiErrorHandler";
import type { SessionId } from "@/types/semantic-types.gen";

interface DeleteSessionsDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  sessionIds: SessionId[];
  onDeleted?: () => void;
}

export const DeleteSessionsDialog = ({ open, onOpenChange, sessionIds, onDeleted }: DeleteSessionsDialogProps) => {
  const { t } = useTranslation();
  const deleteSessionMutation = useDeleteChatSession();
  const { handleSuccess, handleError } = useApiErrorHandler("chat");

  const handleDelete = async () => {
    if (sessionIds.length === 0) return;

    try {
      for (const sessionId of sessionIds) {
        await deleteSessionMutation.mutateAsync(sessionId);
      }
      handleSuccess(t("chat.sessions.bulkDeleteSuccess"));
      onDeleted?.();
      onOpenChange(false);
    } catch (error) {
      handleError(error, t("chat.sessions.bulkDeleteError"));
    }
  };

  if (sessionIds.length === 0) return null;

  return (
    <IntentAlertDialog
      state={{ open, onOpenChange }}
      content={{
        intent: "destructive",
        icon: Trash2,
        title: t("chat.sessions.bulk.deleteTitle"),
        description: t("chat.sessions.bulk.deleteDescription", { count: sessionIds.length }),
        cancelLabel: t("common.actions.cancel"),
      }}
      actions={{
        primary: {
          label: t("common.actions.delete"),
          loadingLabel: t("common.states.deleting"),
          loading: deleteSessionMutation.isPending,
          disabled: deleteSessionMutation.isPending,
          variant: "destructive",
          icon: Trash2,
          onClick: () => void handleDelete(),
        },
      }}
    />
  );
};

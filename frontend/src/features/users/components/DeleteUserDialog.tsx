import { Trash2 } from "lucide-react";
import { useTranslation } from "react-i18next";
import { IntentAlertDialog } from "@/components/ui/intent-alert-dialog";
import { useDeleteUser } from "@/hooks/api/useUsers";
import { useAuth } from "@/hooks/auth/useAuth";
import type { UserResponse } from "@/types/api/types.gen";

interface DeleteUserDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  user: UserResponse;
  onSuccess: () => void;
}

export const DeleteUserDialog = ({ open, onOpenChange, user, onSuccess }: DeleteUserDialogProps) => {
  const { t } = useTranslation();
  const { user: currentUser } = useAuth();
  const deleteUserMutation = useDeleteUser();

  const isSelfDelete = currentUser?.id === user.id;

  const handleDelete = () => {
    if (isSelfDelete || !user.id) {
      return;
    }
    deleteUserMutation.mutate(user.id, {
      onSuccess: () => {
        onSuccess();
      },
    });
  };

  return (
    <IntentAlertDialog
      state={{
        open: open,
        onOpenChange: onOpenChange,
      }}
      content={{
        intent: "destructive",
        icon: Trash2,
        title: t("users.delete.title"),
        description: isSelfDelete
          ? t("users.delete.cannotDeleteSelf")
          : t("users.delete.confirmMessage", { username: user.username }),
        cancelLabel: t("common.actions.cancel"),
      }}
      actions={{
        primary: {
          label: t("common.actions.delete"),
          loadingLabel: t("common.states.deleting"),
          loading: deleteUserMutation.isPending,
          disabled: isSelfDelete,
          variant: "destructive",
          icon: Trash2,
          onClick: handleDelete,
        },
      }}
    />
  );
};

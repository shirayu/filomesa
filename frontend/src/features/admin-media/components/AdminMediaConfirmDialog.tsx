import { Search, Trash2 } from "lucide-react";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { IntentAlertDialog } from "@/components/ui/intent-alert-dialog";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import type { AdminMediaOperationResponse } from "@/types/api/types.gen";
import type { TranslationFunction } from "@/types/translation";
import type { AdminMediaConfirmAction } from "../types/adminMediaActions";
import { AdminMediaOperationResultSection } from "./AdminMediaOperationResultSection";

interface AdminMediaConfirmDialogProps {
  action: AdminMediaConfirmAction | null;
  onOpenChange: (open: boolean) => void;
  onDryRun: () => void | Promise<void>;
  onConfirm: (reason: string) => void | Promise<void>;
  dryRunResult: AdminMediaOperationResponse | null;
  isDryRunPending: boolean;
  isConfirmPending: boolean;
}

export function AdminMediaConfirmDialog({
  action,
  onOpenChange,
  onDryRun,
  onConfirm,
  dryRunResult,
  isDryRunPending,
  isConfirmPending,
}: AdminMediaConfirmDialogProps) {
  const { t } = useTranslation();
  const [reason, setReason] = useState("");
  const dialog = action ? getConfirmDialog(action, t) : null;
  const reasonRequired = Boolean(action);
  const supportsDryRun = action?.kind !== "runScan";
  const canConfirm = !reasonRequired || reason.trim().length > 0;

  const handleOpenChange = (open: boolean) => {
    if (!open) setReason("");
    onOpenChange(open);
  };

  return (
    <IntentAlertDialog
      state={{
        open: Boolean(action),
        onOpenChange: handleOpenChange,
      }}
      content={{
        intent: "destructive",
        icon: Trash2,
        title: dialog?.title ?? "",
        description: (
          <div className="space-y-3">
            <div>{dialog?.description}</div>
            {reasonRequired && (
              <div className="space-y-1">
                <Label htmlFor="admin-media-confirm-reason">{t("admin.media.dialogs.reasonLabel")}</Label>
                <Textarea
                  id="admin-media-confirm-reason"
                  value={reason}
                  onChange={(event) => setReason(event.target.value)}
                  placeholder={t("admin.media.dialogs.reasonPlaceholder")}
                />
              </div>
            )}
            {dryRunResult && <AdminMediaOperationResultSection result={dryRunResult} />}
          </div>
        ),
        cancelLabel: t("common.actions.cancel"),
      }}
      actions={{
        primary: {
          label: dialog?.confirm ?? "",
          variant: "destructive",
          icon: Trash2,
          disabled: !canConfirm,
          loading: isConfirmPending,
          onClick: () => {
            void Promise.resolve(onConfirm(reason.trim())).catch(() => undefined);
          },
        },
        secondary: supportsDryRun
          ? {
              label: t("admin.media.dialogs.dryRun"),
              variant: "outline",
              icon: Search,
              loading: isDryRunPending,
              onClick: () => {
                void Promise.resolve(onDryRun()).catch(() => undefined);
              },
            }
          : undefined,
      }}
    />
  );
}

function getConfirmDialog(action: AdminMediaConfirmAction, t: TranslationFunction) {
  if (action.kind === "deleteAssets") {
    return {
      title: t("admin.media.dialogs.deleteAssets.title"),
      description: t("admin.media.dialogs.deleteAssets.description", { count: action.items.length }),
      confirm: t("admin.media.dialogs.deleteAssets.confirm"),
    };
  }
  if (action.kind === "retryDeleting") {
    return {
      title: t("admin.media.dialogs.retryDeleting.title"),
      description: t("admin.media.dialogs.retryDeleting.description", { count: action.items.length }),
      confirm: t("admin.media.dialogs.retryDeleting.confirm"),
    };
  }
  if (action.kind === "deleteOrphans") {
    return {
      title: t("admin.media.dialogs.deleteOrphans.title"),
      description: t("admin.media.dialogs.deleteOrphans.description", { count: action.items.length }),
      confirm: t("admin.media.dialogs.deleteOrphans.confirm"),
    };
  }
  return {
    title: t("admin.media.dialogs.runScan.title"),
    description: t("admin.media.dialogs.runScan.description"),
    confirm: t("admin.media.dialogs.runScan.confirm"),
  };
}

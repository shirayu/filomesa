import { Download, FileText } from "lucide-react";
import { useTranslation } from "react-i18next";
import { IntentAlertDialog } from "@/components/ui/intent-alert-dialog";

interface ChatExportDropDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onImport: () => void;
  onAttach?: () => void;
}

/**
 * Dialog shown when a chat-session export file is drag-and-dropped. Asks the
 * user whether to import it as a chat session, attach it as a text file, or
 * cancel when attaching is supported for the dropped file.
 */
export const ChatExportDropDialog = ({ open, onOpenChange, onImport, onAttach }: ChatExportDropDialogProps) => {
  const { t } = useTranslation();

  return (
    <IntentAlertDialog
      state={{
        open: open,
        onOpenChange: onOpenChange,
      }}
      content={{
        intent: "info",
        icon: FileText,
        title: t("chat.actions.chatExportDropTitle"),
        description: t("chat.actions.chatExportDropDescription"),
        cancelLabel: t("common.actions.cancel"),
      }}
      actions={{
        primary: {
          label: t("chat.actions.chatExportDropImport"),
          variant: "default",
          icon: Download,
          onClick: onImport,
        },
        secondary: onAttach
          ? {
              label: t("chat.actions.chatExportDropAttach"),
              variant: "outline",
              onClick: onAttach,
            }
          : undefined,
      }}
    />
  );
};

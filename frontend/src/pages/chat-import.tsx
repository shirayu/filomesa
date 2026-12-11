import { ImportIcon } from "lucide-react";
import { type ChangeEvent, useRef } from "react";
import { useTranslation } from "react-i18next";
import { PageSection } from "@/components/layout/body";
import { ListPageTemplate, PageTemplateSection } from "@/components/layout/page-templates";
import { Button } from "@/components/ui/button";
import { getRouteDisplayIcon, getRouteDisplayTone } from "@/constants/route-meta";
import { ROUTES } from "@/constants/routes.gen";
import { useChatImport } from "@/features/chat/import-export/useChatImport";
import { useNotificationActions } from "@/hooks/useNotifications";
import { usePageTitle } from "@/hooks/usePageTitle";

export const ChatImportPage = () => {
  const { t } = useTranslation();
  const { notify } = useNotificationActions();
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const ChatImportIcon = getRouteDisplayIcon(ROUTES.CHAT_IMPORT);
  const chatImportTone = getRouteDisplayTone(ROUTES.CHAT_IMPORT);

  usePageTitle(t("chatImport.title"));

  const { handleImportFromFile, isImporting } = useChatImport(() => {
    notify({ kind: "user-message", level: "success", source: "chat", message: t("chatImport.success") });
  });

  const handleFileChange = (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file) return;
    void handleImportFromFile(file).catch(() => {});
  };

  return (
    <ListPageTemplate
      header={{
        title: t("chatImport.title"),
        icon: ChatImportIcon,
        iconClassName: chatImportTone.icon,
        iconSurfaceClassName: chatImportTone.surface,
      }}
    >
      <PageTemplateSection>
        <PageSection contentClassName="space-y-4">
          <p className="text-sm text-muted-foreground">{t("chatImport.description")}</p>
          <Button
            type="button"
            onClick={() => fileInputRef.current?.click()}
            disabled={isImporting}
            data-testid="chat-import-trigger"
          >
            <ImportIcon className="mr-2 h-4 w-4" />
            {isImporting ? t("chatImport.importing") : t("chatImport.action")}
          </Button>
          <input
            ref={fileInputRef}
            type="file"
            accept=".zip,application/zip,application/x-zip-compressed"
            className="hidden"
            onChange={handleFileChange}
            data-testid="chat-import-file-input"
          />
        </PageSection>
      </PageTemplateSection>
    </ListPageTemplate>
  );
};

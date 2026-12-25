import { Copy, Eye, EyeOff } from "lucide-react";
import { useTranslation } from "react-i18next";
import { DetailModalTemplate, ModalActions } from "@/components/layout/modal-templates";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { ROUTES } from "@/constants/routes.gen";
import { useApiKeyDisplay } from "@/features/api-keys/hooks/useApiKeyDisplay";

interface ApiKeySuccessDialogProps {
  open: boolean;
  onClose: () => void;
  apiKey: string;
}

export const ApiKeySuccessDialog = ({ open, onClose, apiKey }: ApiKeySuccessDialogProps) => {
  const { t } = useTranslation();
  const { showApiKey, toggleApiKeyVisibility, copyApiKey } = useApiKeyDisplay();

  const handleCopyApiKey = () => {
    void copyApiKey(apiKey);
  };

  return (
    <DetailModalTemplate
      open={open}
      onOpenChange={onClose}
      route={ROUTES.ADMIN_API_KEYS}
      title={t("apiKeys.create.title")}
      description={t("apiKeys.create.success")}
      width="sm"
      footer={
        <ModalActions
          primary={{
            label: t("common.actions.close"),
            onClick: onClose,
          }}
        />
      }
    >
      <div className="space-y-4">
        <div className="space-y-2">
          <Label>{t("apiKeys.create.apiKeyLabel")}</Label>
          <div className="flex items-center space-x-2">
            <div className="flex-1 relative">
              <Input
                type={showApiKey ? "text" : "password"}
                value={apiKey}
                readOnly
                spellCheck={false}
                autoComplete="off"
                className="font-mono text-sm pr-10"
              />
              <Button
                type="button"
                variant="ghost"
                size="sm"
                className="absolute right-0 top-0 h-full px-3"
                onClick={toggleApiKeyVisibility}
                aria-label={showApiKey ? t("apiKeys.actions.hide") : t("apiKeys.actions.show")}
                title={showApiKey ? t("apiKeys.actions.hide") : t("apiKeys.actions.show")}
              >
                {showApiKey ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
              </Button>
            </div>
            <Button
              type="button"
              variant="ghost"
              size="sm"
              onClick={handleCopyApiKey}
              aria-label={t("apiKeys.actions.copy")}
              title={t("apiKeys.actions.copy")}
              data-testid="api-key-copy-button"
            >
              <Copy className="h-4 w-4" />
            </Button>
          </div>
        </div>
      </div>
    </DetailModalTemplate>
  );
};

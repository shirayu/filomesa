import { FlaskConical } from "lucide-react";
import { useTranslation } from "react-i18next";
import { Button } from "@/components/ui/button";
import { Popover, PopoverCloseButton, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { SERVER_ERROR_CODE } from "@/types/api/contracts.gen";
import { useNotificationActions } from "./NotificationProvider";
import { redactClientContext } from "./redact";

export const NotificationTestPopover = () => {
  const { t } = useTranslation();
  const { notify } = useNotificationActions();

  const sendSuccessTest = () => {
    notify({
      kind: "user-message",
      level: "success",
      source: "settings",
      message: t("notifications.test.messages.success"),
    });
  };

  const sendInfoTest = () => {
    notify({
      kind: "user-message",
      level: "info",
      source: "settings",
      message: t("notifications.test.messages.info"),
    });
  };

  const sendWarningTest = () => {
    notify({
      kind: "user-message",
      level: "warning",
      source: "settings",
      message: t("notifications.test.messages.warning"),
      details: {
        detail: t("notifications.test.messages.warningDetail"),
        context: redactClientContext({
          triggeredBy: "notification-center-test",
          sampleToken: "should-be-redacted",
        }),
      },
    });
  };

  const sendErrorTest = () => {
    notify({
      kind: "user-message",
      level: "error",
      source: "settings",
      message: t("notifications.test.messages.error"),
      details: {
        detail: t("notifications.test.messages.errorDetail"),
        context: redactClientContext({
          triggeredBy: "notification-center-test",
          sampleToken: "should-be-redacted",
        }),
      },
      error: {
        code: SERVER_ERROR_CODE.INTERNAL_ERROR,
        retryable: false,
      },
    });
  };

  return (
    <Popover>
      <PopoverTrigger asChild>
        <Button type="button" size="icon-sm" variant="outline" aria-label={t("notifications.test.trigger")}>
          <FlaskConical className="h-3.5 w-3.5" />
        </Button>
      </PopoverTrigger>
      <PopoverContent align="end" className="w-64 space-y-3">
        <PopoverCloseButton closeLabel={t("common.actions.close")} />
        <div className="pr-6">
          <p className="text-sm font-semibold">{t("notifications.test.title")}</p>
          <p className="text-xs text-muted-foreground">{t("notifications.test.description")}</p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Button type="button" variant="ghost" size="sm" onClick={sendSuccessTest}>
            {t("notifications.center.levels.success")}
          </Button>
          <Button type="button" variant="ghost" size="sm" onClick={sendInfoTest}>
            {t("notifications.center.levels.info")}
          </Button>
          <Button type="button" variant="ghost" size="sm" onClick={sendWarningTest}>
            {t("notifications.center.levels.warning")}
          </Button>
          <Button type="button" variant="ghost" size="sm" onClick={sendErrorTest}>
            {t("notifications.test.errorWithDetail")}
          </Button>
        </div>
      </PopoverContent>
    </Popover>
  );
};

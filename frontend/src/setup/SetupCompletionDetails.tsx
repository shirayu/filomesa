import { useTranslation } from "react-i18next";
import { ComposeEngineSelector, formatComposeCommand, useComposeEngine } from "./ComposeEngineSelector";
import { SetupCommandCode } from "./SetupCommandCode";

export function SetupCompletionDetails() {
  const { t } = useTranslation();
  const { engine } = useComposeEngine();
  const command = formatComposeCommand(t("setup.commands.startApp"), engine);

  return (
    <div className="w-full space-y-4 text-left text-sm">
      <p>{t("setup.handoff.instruction")}</p>
      <ComposeEngineSelector />
      <SetupCommandCode command={command} />
      <p className="text-muted-foreground">{t("setup.handoff.afterStarting")}</p>
    </div>
  );
}

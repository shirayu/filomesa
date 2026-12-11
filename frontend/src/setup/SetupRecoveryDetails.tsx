import { useTranslation } from "react-i18next";
import { ComposeEngineSelector, formatComposeCommand, useComposeEngine } from "./ComposeEngineSelector";
import { SetupCommandCode } from "./SetupCommandCode";

export function SetupRecoveryDetails() {
  const { t } = useTranslation();
  const { engine } = useComposeEngine();

  return (
    <div className="w-full space-y-5 text-left text-sm">
      <ComposeEngineSelector />
      <section className="space-y-2">
        <h2 className="font-semibold">{t("setup.errors.nextStepsTitle")}</h2>
        <ol className="list-decimal space-y-2 pl-5 text-muted-foreground">
          <li>
            <span>{t("setup.errors.checkServices")}</span>
            <SetupCommandCode command={formatComposeCommand(t("setup.commands.status"), engine)} />
          </li>
          <li>
            <span>{t("setup.errors.readLogs")}</span>
            <SetupCommandCode command={formatComposeCommand(t("setup.commands.logs"), engine)} />
          </li>
        </ol>
      </section>
      <section className="space-y-3">
        <h2 className="font-semibold">{t("setup.errors.recoveryPathsTitle")}</h2>
        <div className="space-y-3">
          <section className="space-y-2 rounded-md border border-border/60 bg-muted/30 p-4">
            <h3 className="font-semibold">{t("setup.errors.firstInstallTitle")}</h3>
            <p className="text-muted-foreground">{t("setup.errors.firstInstall")}</p>
            <SetupCommandCode command={formatComposeCommand(t("setup.commands.claim"), engine)} />
          </section>
          <section className="space-y-2 rounded-md border border-border/60 bg-muted/30 p-4">
            <h3 className="font-semibold">{t("setup.errors.completedInstallTitle")}</h3>
            <p className="text-muted-foreground">{t("setup.errors.completedInstall")}</p>
            <SetupCommandCode command={formatComposeCommand(t("setup.commands.startApp"), engine)} />
          </section>
        </div>
      </section>
    </div>
  );
}

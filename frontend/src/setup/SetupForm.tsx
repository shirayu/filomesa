import { AlertCircle } from "lucide-react";
import type { FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { PasswordRequirements } from "@/components/auth/PasswordRequirements";
import { SettingsGroup } from "@/components/layout/body";
import { SURFACE_LAYOUT } from "@/components/layout/layout-tokens";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardFooter, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import type { CompleteSetupRequestWritable } from "@/types/setup-api/types.gen";
import { ComposeEngineSelector, formatComposeCommand, useComposeEngine } from "./ComposeEngineSelector";
import { Field } from "./components";
import { SetupCommandCode } from "./SetupCommandCode";

export type SetupFields = Omit<CompleteSetupRequestWritable, "claim_generation"> & { claim_generation: string };

interface SetupFormState {
  readonly fields: SetupFields;
  readonly confirmation: string;
  readonly errorMessage: string | null;
  readonly requiredFieldsComplete: boolean;
  readonly passwordMismatch: boolean;
}

interface SetupFormActions {
  readonly onFieldChange: (field: keyof SetupFields, value: string) => void;
  readonly onClaimChange: (value: string) => void;
  readonly onSubmit: (event: FormEvent<HTMLFormElement>) => void;
  readonly onConfirmationChange: (value: string) => void;
}

interface SetupFormProps {
  readonly state: SetupFormState;
  readonly actions: SetupFormActions;
}

export function SetupForm({ state, actions }: SetupFormProps) {
  const { t } = useTranslation();
  const { engine } = useComposeEngine();
  const { fields, confirmation, errorMessage, requiredFieldsComplete, passwordMismatch } = state;
  const { onFieldChange, onClaimChange, onSubmit, onConfirmationChange } = actions;
  const claimValue =
    fields.claim_generation !== "" && fields.claim_token !== ""
      ? `${fields.claim_generation}:${fields.claim_token}`
      : fields.claim_token;

  return (
    <main className="min-h-screen bg-background px-4 py-10 text-foreground">
      <Card className="mx-auto w-full max-w-4xl">
        <CardHeader>
          <CardTitle>{t("setup.title")}</CardTitle>
        </CardHeader>
        <form onSubmit={onSubmit}>
          <CardContent className="space-y-5">
            <SettingsGroup title={t("setup.sections.claim")} category="operations">
              <div className="space-y-4 rounded-md border border-border/60 bg-muted/30 p-4 text-sm">
                <p className="text-muted-foreground">{t("setup.claim.instructions")}</p>
                <div className="space-y-3">
                  <ComposeEngineSelector />
                  <SetupCommandCode command={formatComposeCommand(t("setup.commands.claim"), engine)} />
                </div>
                <div className="border-t border-border/60 pt-3">
                  <p className="text-muted-foreground">
                    {t("setup.claim.example")}{" "}
                    <code className="break-all rounded bg-background px-1.5 py-1 font-mono text-xs text-foreground">
                      1:e2Bsbez1ZSoZ_mTMcdGOIg
                    </code>
                  </p>
                </div>
              </div>
              <Field label={t("setup.claim.code")} id="setup-claim-code" required>
                <Input
                  id="setup-claim-code"
                  type="password"
                  autoComplete="one-time-code"
                  className={SURFACE_LAYOUT.settingsField.control}
                  value={claimValue}
                  onChange={(event) => onClaimChange(event.target.value)}
                  required
                />
              </Field>
            </SettingsGroup>
            <SettingsGroup title={t("setup.sections.administrator")} category="access">
              <Field label={t("common.labels.username")} id="setup-admin-username" required>
                <Input
                  id="setup-admin-username"
                  type="text"
                  autoComplete="username"
                  className={SURFACE_LAYOUT.settingsField.control}
                  value={fields.admin_username}
                  onChange={(event) => onFieldChange("admin_username", event.target.value)}
                  required
                />
              </Field>
              <Field label={t("common.labels.email")} id="setup-admin-email">
                <Input
                  id="setup-admin-email"
                  type="email"
                  autoComplete="email"
                  className={SURFACE_LAYOUT.settingsField.control}
                  value={fields.admin_email ?? ""}
                  onChange={(event) => onFieldChange("admin_email", event.target.value)}
                />
              </Field>
              <Field label={t("common.labels.password")} id="setup-admin-password" required>
                <Input
                  id="setup-admin-password"
                  type="password"
                  autoComplete="new-password"
                  className={SURFACE_LAYOUT.settingsField.control}
                  value={fields.admin_password}
                  onChange={(event) => onFieldChange("admin_password", event.target.value)}
                  required
                />
                <PasswordRequirements password={fields.admin_password} />
              </Field>
              <Field
                label={t("setup.confirmPassword")}
                id="setup-admin-password-confirmation"
                required
                error={passwordMismatch ? t("setup.errors.passwordMismatch") : undefined}
              >
                <Input
                  id="setup-admin-password-confirmation"
                  type="password"
                  autoComplete="new-password"
                  className={SURFACE_LAYOUT.settingsField.control}
                  value={confirmation}
                  onChange={(event) => onConfirmationChange(event.target.value)}
                  required
                />
              </Field>
            </SettingsGroup>
            {errorMessage && (
              <Alert variant="destructive">
                <AlertCircle className="h-4 w-4" />
                <AlertDescription>{errorMessage}</AlertDescription>
              </Alert>
            )}
          </CardContent>
          <CardFooter>
            <Button type="submit" className="w-full" disabled={!requiredFieldsComplete}>
              {t("setup.actions.complete")}
            </Button>
          </CardFooter>
        </form>
      </Card>
    </main>
  );
}

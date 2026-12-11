import { AlertCircle, CheckCircle2, LoaderCircle } from "lucide-react";
import type { ReactNode } from "react";
import { useTranslation } from "react-i18next";
import { SettingsFormRow, settingsDefaultNone } from "@/components/layout/body";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Label } from "@/components/ui/label";

export function Field({
  label,
  id,
  children,
  required = false,
  error,
}: {
  label: string;
  id: string;
  children: ReactNode;
  required?: boolean;
  error?: ReactNode;
}) {
  const { t } = useTranslation();

  return (
    <SettingsFormRow
      defaultHint={settingsDefaultNone("bootstrap")}
      label={
        <div className="flex items-center gap-2">
          <Label htmlFor={id}>{label}</Label>
          {required ? (
            <>
              <span aria-hidden="true" className="ml-1 text-red-500">
                *
              </span>
              <span className="sr-only">{t("setup.fields.required")}</span>
            </>
          ) : null}
        </div>
      }
      control={
        <div className="space-y-2">
          {children}
          {error ? (
            <div className="text-sm text-destructive" role="alert">
              {error}
            </div>
          ) : null}
        </div>
      }
    />
  );
}

export function StatusCard({
  title,
  message,
  detail,
  action,
  onAction,
  kind,
}: {
  title?: string;
  message: string;
  detail?: ReactNode;
  action?: string;
  onAction?: () => void;
  kind?: "loading" | "success" | "error";
}) {
  const icon =
    kind === "error" ? (
      <AlertCircle className="h-8 w-8 text-destructive" aria-hidden="true" />
    ) : kind === "success" || (kind === undefined && action) ? (
      <CheckCircle2 className="h-8 w-8 text-primary" aria-hidden="true" />
    ) : (
      <LoaderCircle className="h-8 w-8 animate-spin" aria-hidden="true" />
    );

  return (
    <main className="flex min-h-screen items-center justify-center bg-background px-4 text-foreground">
      <Card className={detail ? "w-full max-w-2xl" : "w-full max-w-md"}>
        <CardContent className="flex flex-col items-center gap-4 p-8 text-center">
          {icon}
          {title ? <h1 className="text-xl font-semibold tracking-tight">{title}</h1> : null}
          <p>{message}</p>
          {detail}
          {action && onAction && <Button onClick={onAction}>{action}</Button>}
        </CardContent>
      </Card>
    </main>
  );
}

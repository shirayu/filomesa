import { AlertCircle } from "lucide-react";
import { useTranslation } from "react-i18next";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardFooter, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useRegisterModalActivity } from "@/components/ui/modal-activity";
import type { LoginError } from "@/hooks/auth/loginError";
import type { BodyLoginAuthLoginPost } from "@/types/api/types.gen";

interface AuthExpiredOverlayProps {
  isLoggingIn: boolean;
  login: (credentials: BodyLoginAuthLoginPost, options?: { redirect?: boolean }) => void;
  loginError: LoginError | null;
}

export const AuthExpiredOverlay = ({ isLoggingIn, login, loginError }: AuthExpiredOverlayProps) => {
  useRegisterModalActivity();
  const { t } = useTranslation();
  const clientErrorCode = loginError?.code;

  const handleSubmit = (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const formData = new FormData(event.currentTarget);
    const username = formData.get("username");
    const password = formData.get("password");
    if (typeof username !== "string" || typeof password !== "string") {
      return;
    }
    login(
      {
        username,
        password,
      },
      { redirect: false },
    );
  };

  return (
    <div className="pointer-events-none fixed inset-0 z-50 flex items-center justify-center p-4">
      <div aria-hidden="true" className="pointer-events-none absolute inset-0 bg-black/80" />
      <Card
        aria-labelledby="auth-expired-dialog-title"
        className="pointer-events-auto relative w-full max-w-md"
        role="dialog"
      >
        <CardHeader>
          <CardTitle id="auth-expired-dialog-title">{t("auth.sessionExpired.title")}</CardTitle>
          <CardDescription>{t("auth.sessionExpired.description")}</CardDescription>
        </CardHeader>
        <form onSubmit={handleSubmit}>
          <CardContent className="space-y-4">
            <div className="space-y-2">
              <Label htmlFor="auth-expired-username" className="sr-only">
                {t("common.labels.username")}
              </Label>
              <Input
                id="auth-expired-username"
                name="username"
                type="text"
                required
                placeholder={t("common.labels.username")}
                autoComplete="username"
              />
            </div>
            <div className="space-y-2">
              <Label htmlFor="auth-expired-password" className="sr-only">
                {t("common.labels.password")}
              </Label>
              <Input
                id="auth-expired-password"
                name="password"
                type="password"
                required
                placeholder={t("common.labels.password")}
                autoComplete="current-password"
              />
            </div>
            {clientErrorCode && (
              <Alert variant="destructive">
                <AlertCircle className="h-4 w-4" />
                <AlertDescription>{t(clientErrorCode)}</AlertDescription>
              </Alert>
            )}
          </CardContent>
          <CardFooter>
            <Button type="submit" className="w-full" disabled={isLoggingIn}>
              {isLoggingIn ? t("common.states.loggingIn") : t("auth.sessionExpired.submit")}
            </Button>
          </CardFooter>
        </form>
      </Card>
    </div>
  );
};

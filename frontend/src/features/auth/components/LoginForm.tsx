import { AlertCircle } from "lucide-react";
import { useTranslation } from "react-i18next";
import { useLocation } from "react-router";
import { z } from "zod";
import { VIEWPORT_LAYOUT } from "@/components/layout/layout-tokens";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardFooter, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { SEMANTIC_COLORS } from "@/constants/ui";
import { useAuth } from "@/hooks/auth/useAuth";

const loginRedirectStateSchema = z.object({
  from: z.object({
    pathname: z.string(),
    search: z.string(),
    hash: z.string(),
  }),
});

export const LoginForm = () => {
  const { login, isLoggingIn, loginError } = useAuth();
  const { t } = useTranslation();
  const location = useLocation();
  const clientErrorCode = loginError?.code;

  const parsedState = loginRedirectStateSchema.safeParse(location.state);
  const redirectTo = parsedState.success
    ? `${parsedState.data.from.pathname}${parsedState.data.from.search}${parsedState.data.from.hash}`
    : undefined;

  const handleSubmit = (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const formData = new FormData(e.currentTarget);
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
      { redirectTo },
    );
  };

  return (
    <div className={`${VIEWPORT_LAYOUT.minimum} flex items-center justify-center ${SEMANTIC_COLORS.BACKGROUND_LIGHT}`}>
      <Card className="w-full max-w-md">
        <CardHeader>
          <CardTitle>{t("auth.login.title")}</CardTitle>
          <CardDescription>{t("auth.login.description")}</CardDescription>
        </CardHeader>
        <form onSubmit={handleSubmit}>
          <CardContent className="space-y-4">
            <div className="space-y-2">
              <Label htmlFor="login-username" className="sr-only">
                {t("common.labels.username")}
              </Label>
              <Input
                id="login-username"
                name="username"
                type="text"
                required
                placeholder={t("common.labels.username")}
                autoComplete="username"
              />
            </div>
            <div className="space-y-2">
              <Label htmlFor="login-password" className="sr-only">
                {t("common.labels.password")}
              </Label>
              <Input
                id="login-password"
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
              {isLoggingIn ? t("common.states.loggingIn") : t("common.actions.login")}
            </Button>
          </CardFooter>
        </form>
      </Card>
    </div>
  );
};

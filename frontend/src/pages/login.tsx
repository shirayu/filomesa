import { useTranslation } from "react-i18next";
import { DetailPageTemplate } from "@/components/layout/page-templates";
import { LoginForm } from "@/features/auth/components/LoginForm";
import { usePageTitle } from "@/hooks/usePageTitle";

export const LoginPage = () => {
  const { t } = useTranslation();
  usePageTitle(t("auth.login.title"));

  return (
    <DetailPageTemplate variant="bare">
      <LoginForm />
    </DetailPageTemplate>
  );
};

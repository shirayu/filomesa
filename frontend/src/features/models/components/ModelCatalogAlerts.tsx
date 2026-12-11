import { AlertTriangle } from "lucide-react";
import { useTranslation } from "react-i18next";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import type { ProviderId } from "@/types/semantic-types.gen";

type ModelCatalogAlertsProps = {
  error: unknown;
  partialErrors: { provider_id: ProviderId; message: string }[];
};

export const ModelCatalogAlerts = ({ error, partialErrors }: ModelCatalogAlertsProps) => {
  const { t } = useTranslation();

  return (
    <>
      {error ? (
        <Alert variant="destructive">
          <AlertTitle>{t("models.library.loadFailedTitle")}</AlertTitle>
          <AlertDescription>{t("models.library.loadFailed")}</AlertDescription>
        </Alert>
      ) : null}
      {partialErrors.length > 0 ? (
        <Alert>
          <AlertTriangle className="h-4 w-4" />
          <AlertTitle>{t("models.library.partialErrorsTitle")}</AlertTitle>
          <AlertDescription>
            <ul className="mt-2 list-disc space-y-1 pl-5">
              {partialErrors.map((partialError) => (
                <li key={partialError.provider_id}>
                  <span className="font-medium">{partialError.provider_id}</span>: {partialError.message}
                </li>
              ))}
            </ul>
          </AlertDescription>
        </Alert>
      ) : null}
    </>
  );
};

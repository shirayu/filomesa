import { useTranslation } from "react-i18next";
import { DetailModalTemplate, ModalFormBody, ModalFormSection } from "@/components/layout/modal-templates";
import { ROUTES } from "@/constants/routes.gen";
import type { LicenseEntry, LicenseInventory } from "./inventory";

const isSafeReference = (value: string): boolean => {
  try {
    return new URL(value).protocol === "https:";
  } catch {
    return false;
  }
};

const entryText = (entry: LicenseEntry, inventory: LicenseInventory): string =>
  entry.license_text_sha256 ? inventory.license_texts[entry.license_text_sha256] : "";

export function LicenseDetailsModal({
  entry,
  inventory,
  onClose,
}: {
  entry: LicenseEntry | null;
  inventory: LicenseInventory;
  onClose: () => void;
}) {
  const { t } = useTranslation();
  return (
    <DetailModalTemplate
      open={entry !== null}
      onOpenChange={(open) => {
        if (!open) onClose();
      }}
      route={ROUTES.LICENSES}
      labelledBy="license-package-title"
      title={entry?.name ?? ""}
      description={entry ? `${entry.ecosystem} · ${entry.version}` : undefined}
      width="lg"
    >
      {entry ? (
        <ModalFormBody density="compact">
          <ModalFormSection title={t("licenses.packageInfo")}>
            <dl className="grid gap-3 text-sm sm:grid-cols-2">
              <div className="min-w-0">
                <dt className="text-muted-foreground">{t("licenses.ecosystemColumnLabel")}</dt>
                <dd className="break-words">{entry.ecosystem}</dd>
              </div>
              <div className="min-w-0">
                <dt className="text-muted-foreground">{t("licenses.versionLabel")}</dt>
                <dd className="break-all">{entry.version}</dd>
              </div>
              <div className="min-w-0 sm:col-span-2">
                <dt className="text-muted-foreground">{t("licenses.licenseLabel")}</dt>
                <dd className="break-words">{entry.license}</dd>
              </div>
              {entry.origins.length > 0 ? (
                <div className="min-w-0 sm:col-span-2">
                  <dt className="text-muted-foreground">{t("licenses.origins")}</dt>
                  <dd className="break-words">{entry.origins.join(", ")}</dd>
                </div>
              ) : null}
              {entry.frontend_bundles.length > 0 ? (
                <div className="min-w-0 sm:col-span-2">
                  <dt className="text-muted-foreground">{t("licenses.bundles")}</dt>
                  <dd className="break-words">{entry.frontend_bundles.join(", ")}</dd>
                </div>
              ) : null}
              {entry.reference_url && isSafeReference(entry.reference_url) ? (
                <div className="sm:col-span-2">
                  <a
                    className="break-all text-primary underline underline-offset-4"
                    href={entry.reference_url}
                    target="_blank"
                    rel="noreferrer"
                  >
                    {t("licenses.openReference")}
                  </a>
                </div>
              ) : null}
            </dl>
          </ModalFormSection>
          <ModalFormSection title={t("licenses.licenseText")}>
            {entryText(entry, inventory) ? (
              <pre className="max-h-[60vh] overflow-auto whitespace-pre-wrap break-words rounded-md bg-muted p-4 text-xs leading-relaxed">
                {entryText(entry, inventory)}
              </pre>
            ) : (
              <p className="text-sm text-muted-foreground">{t("licenses.licenseTextUnavailable")}</p>
            )}
          </ModalFormSection>
        </ModalFormBody>
      ) : null}
    </DetailModalTemplate>
  );
}

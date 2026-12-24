import { useCallback, useState } from "react";
import { useTranslation } from "react-i18next";
import { useApiErrorHandler } from "@/hooks/api/useApiErrorHandler";
import { useLatestRef } from "@/hooks/useLatestRef";
import { useNotificationActions } from "@/hooks/useNotifications";
import { useSettingMutations } from "@/hooks/useSettingMutations";
import { applySettingImport, type SettingImportSummary } from "./applySettingImport";
import { parseSettingExportEnvelope, SETTING_IMPORT_ERROR_CODE, SettingImportError } from "./userSettingEnvelope";

const settingImportErrorMessage = (code: SettingImportError["code"], t: (key: string) => string): string => {
  switch (code) {
    case SETTING_IMPORT_ERROR_CODE.INVALID_JSON:
      return t("userSettings.exportImport.import.errors.invalidJson");
    case SETTING_IMPORT_ERROR_CODE.SCHEMA_VERSION_MISMATCH:
      return t("userSettings.exportImport.import.errors.schemaVersionMismatch");
    case SETTING_IMPORT_ERROR_CODE.INVALID_SHAPE:
      return t("userSettings.exportImport.import.errors.invalidShape");
  }
};

export type SettingImportOutcome =
  { kind: "validationError"; message: string } | { kind: "applied"; summary: SettingImportSummary };

export const useSettingImport = () => {
  const { t } = useTranslation();
  const { notify } = useNotificationActions();
  const { handleError } = useApiErrorHandler("settings");
  const mutations = useSettingMutations();
  const [isImporting, setIsImporting] = useState(false);
  const [outcome, setOutcome] = useState<SettingImportOutcome | null>(null);
  const mutationsRef = useLatestRef(mutations);

  const importFromFileContent = useCallback(
    async (content: string) => {
      setIsImporting(true);
      setOutcome(null);
      try {
        const envelope = parseSettingExportEnvelope(content);
        const summary = await applySettingImport(envelope, mutationsRef.current);
        setOutcome({ kind: "applied", summary });

        if (summary.failedRegions.length === 0) {
          notify({
            kind: "user-message",
            level: "success",
            source: "settings",
            message: t("userSettings.exportImport.import.messages.success"),
          });
        } else {
          const operationMessage = t("userSettings.exportImport.import.messages.partialFailure");
          const failure = summary.results.find((result) => result.status === "failure");
          handleError(failure?.error, operationMessage);
        }
      } catch (error) {
        if (error instanceof SettingImportError) {
          const message = settingImportErrorMessage(error.code, t);
          setOutcome({ kind: "validationError", message });
          handleError(error, message);
          return;
        }
        const operationMessage = t("userSettings.exportImport.import.messages.failure");
        handleError(error, operationMessage);
      } finally {
        setIsImporting(false);
      }
    },
    [handleError, notify, t, mutationsRef],
  );

  return { isImporting, outcome, importFromFileContent };
};

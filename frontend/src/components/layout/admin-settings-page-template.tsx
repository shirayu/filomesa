import { useQueryClient } from "@tanstack/react-query";
import type { ReactNode } from "react";
import { useCallback, useState } from "react";
import { useTranslation } from "react-i18next";
import { CACHE_KEYS } from "@/constants/cache";
import { useSystemSettings } from "@/hooks/resources/useSettings";
import type { SystemSettingsResponse } from "@/types/api/types.gen";
import {
  getAdminDashboardBackLink,
  SettingsFormPageTemplate,
  type SettingsFormPageTemplateProps,
  type SettingsFormState,
} from "./page-templates";

type AdminSettingsPageTemplateProps = Omit<SettingsFormPageTemplateProps, "backLink" | "children"> & {
  children: (context: {
    settings: SystemSettingsResponse;
    onEditSuccess: () => void;
    setPageFormActions: (actions: AdminSettingsPageFormActions | null) => void;
  }) => ReactNode;
};

export type AdminSettingsPageFormActions = SettingsFormState;

type PageFormCallbacks = Pick<AdminSettingsPageFormActions, "onDiscard" | "onSave">;

/**
 * Holds the page's latest save and discard callbacks outside state, because pages register new
 * identities on every render and storing them in state would loop.
 */
const createPageFormActionSlot = () => {
  let current: PageFormCallbacks | null = null;
  return {
    get: () => current,
    set: (next: PageFormCallbacks | null) => {
      current = next;
    },
  };
};

export function AdminSettingsPageTemplate({ children, ...props }: AdminSettingsPageTemplateProps) {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const { data: settings, isLoading, error } = useSystemSettings();
  const [pageFormActions] = useState(createPageFormActionSlot);
  const [pageFormStatus, setPageFormStatus] = useState<Pick<
    AdminSettingsPageFormActions,
    "hasErrors" | "isDirty" | "isSaving"
  > | null>(null);
  const handlePageFormSave = useCallback(() => pageFormActions.get()?.onSave?.(), [pageFormActions]);
  const handlePageFormDiscard = useCallback(() => pageFormActions.get()?.onDiscard?.(), [pageFormActions]);
  const updatePageFormActions = useCallback(
    (actions: AdminSettingsPageFormActions | null) => {
      pageFormActions.set(actions ? { onDiscard: actions.onDiscard, onSave: actions.onSave } : null);
      setPageFormStatus((current) => {
        if (
          current &&
          actions &&
          current.isDirty === actions.isDirty &&
          current.isSaving === actions.isSaving &&
          current.hasErrors === actions.hasErrors
        ) {
          return current;
        }
        if (!current && !actions) {
          return current;
        }
        return actions ? { hasErrors: actions.hasErrors, isDirty: actions.isDirty, isSaving: actions.isSaving } : null;
      });
    },
    [pageFormActions],
  );

  const handleEditSuccess = () => {
    void queryClient.invalidateQueries({ queryKey: CACHE_KEYS.SYSTEM_SETTINGS || ["system-settings"] });
  };

  const backLink = getAdminDashboardBackLink(t("admin.dashboard.back"));

  const renderState = (content: ReactNode) => (
    <SettingsFormPageTemplate {...props} backLink={backLink}>
      {content}
    </SettingsFormPageTemplate>
  );

  if (isLoading) {
    return renderState(<div className="text-center">{t("common.states.loading")}</div>);
  }

  if (error) {
    return renderState(
      <div className="text-center text-destructive">
        Error loading settings: {error.detail?.[0]?.msg || "Unknown error"}
      </div>,
    );
  }

  if (!settings) {
    return renderState(<div className="text-center">No settings data available</div>);
  }

  return (
    <SettingsFormPageTemplate
      {...props}
      formState={{
        ...props.formState,
        ...(pageFormStatus ? { ...pageFormStatus, onDiscard: handlePageFormDiscard, onSave: handlePageFormSave } : {}),
      }}
      backLink={backLink}
    >
      {children({ settings, onEditSuccess: handleEditSuccess, setPageFormActions: updatePageFormActions })}
    </SettingsFormPageTemplate>
  );
}

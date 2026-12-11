import type { ComponentType } from "react";
import { createContext, type ReactNode, useCallback, useContext, useMemo, useRef, useState } from "react";

interface SettingsHeaderActionsIcon {
  Icon: ComponentType<{ className?: string }>;
  iconClassName?: string;
}

interface SettingsHeaderActionsState {
  isVisible: boolean;
  isDirty: boolean;
  isSaving: boolean;
  hasErrors: boolean;
  icon: SettingsHeaderActionsIcon | undefined;
}

interface SettingsHeaderActionsInput extends SettingsHeaderActionsState {
  onSave?: (() => void) | undefined;
  onDiscard?: (() => void) | undefined;
}

interface SettingsHeaderActionsContextValue {
  settingsHeaderActions: SettingsHeaderActionsState;
  setSettingsHeaderActions: (state: SettingsHeaderActionsInput) => void;
  resetSettingsHeaderActions: () => void;
  invokeSave: () => void;
  invokeDiscard: () => void;
}

const defaultSettingsHeaderActionsState: SettingsHeaderActionsState = {
  isVisible: false,
  isDirty: false,
  isSaving: false,
  hasErrors: false,
  icon: undefined,
};

const SettingsHeaderActionsContext = createContext<SettingsHeaderActionsContextValue | null>(null);

export const SettingsHeaderActionsProvider = ({ children }: { children: ReactNode }) => {
  const [settingsHeaderActions, setSettingsHeaderActionsState] = useState<SettingsHeaderActionsState>(
    defaultSettingsHeaderActionsState,
  );
  const onSaveRef = useRef<(() => void) | undefined>(undefined);
  const onDiscardRef = useRef<(() => void) | undefined>(undefined);

  const setSettingsHeaderActions = useCallback((state: SettingsHeaderActionsInput) => {
    onSaveRef.current = state.onSave;
    onDiscardRef.current = state.onDiscard;
    setSettingsHeaderActionsState((current) => {
      if (
        current.isVisible === state.isVisible &&
        current.isDirty === state.isDirty &&
        current.isSaving === state.isSaving &&
        current.hasErrors === state.hasErrors &&
        current.icon?.Icon === state.icon?.Icon &&
        current.icon?.iconClassName === state.icon?.iconClassName
      ) {
        return current;
      }

      return {
        isVisible: state.isVisible,
        isDirty: state.isDirty,
        isSaving: state.isSaving,
        hasErrors: state.hasErrors,
        icon: state.icon,
      };
    });
  }, []);

  const resetSettingsHeaderActions = useCallback(() => {
    onSaveRef.current = undefined;
    onDiscardRef.current = undefined;
    setSettingsHeaderActionsState((current) => {
      if (
        current.isVisible === defaultSettingsHeaderActionsState.isVisible &&
        current.isDirty === defaultSettingsHeaderActionsState.isDirty &&
        current.isSaving === defaultSettingsHeaderActionsState.isSaving &&
        current.hasErrors === defaultSettingsHeaderActionsState.hasErrors &&
        current.icon === defaultSettingsHeaderActionsState.icon
      ) {
        return current;
      }

      return defaultSettingsHeaderActionsState;
    });
  }, []);

  const invokeSave = useCallback(() => {
    onSaveRef.current?.();
  }, []);

  const invokeDiscard = useCallback(() => {
    onDiscardRef.current?.();
  }, []);

  const value = useMemo(
    () => ({
      settingsHeaderActions,
      setSettingsHeaderActions,
      resetSettingsHeaderActions,
      invokeSave,
      invokeDiscard,
    }),
    [invokeDiscard, invokeSave, resetSettingsHeaderActions, settingsHeaderActions, setSettingsHeaderActions],
  );

  return <SettingsHeaderActionsContext.Provider value={value}>{children}</SettingsHeaderActionsContext.Provider>;
};

export const useSettingsHeaderActions = () => {
  const context = useContext(SettingsHeaderActionsContext);
  if (!context) {
    throw new Error("useSettingsHeaderActions must be used within SettingsHeaderActionsProvider");
  }
  return context;
};

/**
 * No-ops outside SettingsHeaderActionsProvider so pages using
 * SettingsFormPageTemplate can be unit-tested without the app shell.
 */
export const useOptionalSettingsHeaderActions = () => useContext(SettingsHeaderActionsContext);

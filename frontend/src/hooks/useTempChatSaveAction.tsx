import { createContext, type ReactNode, useCallback, useContext, useMemo, useRef, useState } from "react";
import type { SessionId } from "@/types/semantic-types.gen";

interface TempChatSaveActionState {
  isVisible: boolean;
  isDisabled: boolean;
  isSaving: boolean;
}

export type TempChatSaveResult = { status: "saved"; sessionId: SessionId } | { status: "failed" };

interface TempChatSaveActionInput extends TempChatSaveActionState {
  onSave?: (() => Promise<TempChatSaveResult>) | undefined;
}

interface TempChatSaveActionContextValue {
  saveAction: TempChatSaveActionState;
  setSaveAction: (state: TempChatSaveActionInput) => void;
  resetSaveAction: () => void;
  invokeSaveAction: () => Promise<TempChatSaveResult>;
}

const defaultSaveActionState: TempChatSaveActionState = {
  isVisible: false,
  isDisabled: true,
  isSaving: false,
};

const TempChatSaveActionContext = createContext<TempChatSaveActionContextValue | null>(null);

export const TempChatSaveActionProvider = ({ children }: { children: ReactNode }) => {
  const [saveAction, setSaveAction] = useState<TempChatSaveActionState>(defaultSaveActionState);
  const onSaveRef = useRef<(() => Promise<TempChatSaveResult>) | undefined>(undefined);

  const updateSaveAction = useCallback((state: TempChatSaveActionInput) => {
    onSaveRef.current = state.onSave;
    setSaveAction((current) => {
      if (
        current.isVisible === state.isVisible &&
        current.isDisabled === state.isDisabled &&
        current.isSaving === state.isSaving
      ) {
        return current;
      }

      return {
        isVisible: state.isVisible,
        isDisabled: state.isDisabled,
        isSaving: state.isSaving,
      };
    });
  }, []);

  const resetSaveAction = useCallback(() => {
    onSaveRef.current = undefined;
    setSaveAction((current) => {
      if (
        current.isVisible === defaultSaveActionState.isVisible &&
        current.isDisabled === defaultSaveActionState.isDisabled &&
        current.isSaving === defaultSaveActionState.isSaving
      ) {
        return current;
      }

      return defaultSaveActionState;
    });
  }, []);

  const invokeSaveAction = useCallback(async (): Promise<TempChatSaveResult> => {
    return (await onSaveRef.current?.()) ?? { status: "failed" };
  }, []);

  const value = useMemo(
    () => ({
      saveAction,
      setSaveAction: updateSaveAction,
      resetSaveAction,
      invokeSaveAction,
    }),
    [invokeSaveAction, resetSaveAction, saveAction, updateSaveAction],
  );

  return <TempChatSaveActionContext.Provider value={value}>{children}</TempChatSaveActionContext.Provider>;
};

export const useTempChatSaveAction = () => {
  const context = useContext(TempChatSaveActionContext);
  if (!context) {
    throw new Error("useTempChatSaveAction must be used within TempChatSaveActionProvider");
  }
  return context;
};

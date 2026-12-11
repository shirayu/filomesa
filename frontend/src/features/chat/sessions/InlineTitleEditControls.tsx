import { Check, X } from "lucide-react";
import type { KeyboardEvent } from "react";
import { useTranslation } from "react-i18next";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";

type InlineTitleEditControlsProps = {
  state: {
    title: string;
    isUpdating: boolean;
    persistedMutationUnavailableReason?: string;
  };
  actions: {
    onTitleChange: (title: string) => void;
    onSave: () => void;
    onCancel: () => void;
  };
};

export const InlineTitleEditControls = ({ state, actions }: InlineTitleEditControlsProps) => {
  const { t } = useTranslation();

  const handleKeyDown = (event: KeyboardEvent) => {
    if (event.key === "Enter") {
      event.preventDefault();
      actions.onSave();
    } else if (event.key === "Escape") {
      event.preventDefault();
      actions.onCancel();
    }
  };

  return (
    <>
      <Input
        type="text"
        value={state.title}
        onChange={(event) => actions.onTitleChange(event.target.value)}
        onKeyDown={handleKeyDown}
        placeholder={t("chat.sessions.titlePlaceholder")}
        disabled={state.isUpdating}
        className="flex-1"
        autoFocus
      />
      <Button
        variant="ghost"
        size="icon-sm"
        onClick={actions.onSave}
        disabled={state.isUpdating || !state.title.trim() || Boolean(state.persistedMutationUnavailableReason)}
        aria-label={t("common.actions.save")}
        title={state.persistedMutationUnavailableReason}
      >
        <Check className="h-4 w-4" />
      </Button>
      <Button
        variant="ghost"
        size="icon-sm"
        onClick={actions.onCancel}
        disabled={state.isUpdating}
        aria-label={t("common.actions.cancel")}
      >
        <X className="h-4 w-4" />
      </Button>
    </>
  );
};

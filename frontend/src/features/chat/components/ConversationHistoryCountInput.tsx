import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Input } from "@/components/ui/input";
export type ConversationHistoryRange = {
  historyMessageCount: number | null;
  onHistoryMessageCountChange: (count: number | null) => void;
};

export const ConversationHistoryCountInput = ({
  range,
  id,
  className,
}: {
  range: ConversationHistoryRange;
  id: string;
  className: string;
}) => {
  const { t } = useTranslation();
  // While the field is empty mid-edit, keep the draft locally; "all" is committed on blur so a
  // transient clear does not change the history sent to the model.
  const [emptyDraft, setEmptyDraft] = useState(false);
  const hintReference = `${id}-hint`;
  return (
    <>
      <span id={hintReference} className="sr-only">
        {t("chat.parameters.generation.historyRangeHint")}
      </span>
      <Input
        id={id}
        aria-label={t("chat.parameters.generation.historyRange")}
        aria-describedby={hintReference}
        type="number"
        inputMode="numeric"
        min={0}
        step={1}
        placeholder={t("chat.parameters.generation.historyAll")}
        value={emptyDraft ? "" : (range.historyMessageCount ?? "")}
        onBlur={() => {
          if (!emptyDraft) return;
          setEmptyDraft(false);
          range.onHistoryMessageCountChange(null);
        }}
        onChange={(event) => {
          const raw = event.currentTarget.value;
          if (raw === "") {
            setEmptyDraft(true);
            return;
          }
          setEmptyDraft(false);
          const count = Number(raw);
          if (!Number.isSafeInteger(count) || count < 0) return;
          range.onHistoryMessageCountChange(count);
        }}
        className={className}
      />
    </>
  );
};

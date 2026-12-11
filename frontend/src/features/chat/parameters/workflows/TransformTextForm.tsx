import { Plus } from "lucide-react";
import { useTranslation } from "react-i18next";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { asObject, safeParse } from "./stepParamsEditorUtils";
import { OperationCard } from "./TransformTextOperationEditor";
import {
  createOperationKeys,
  DEFAULT_OPERATION,
  getDefaultOperationByType,
  moveItem,
  type OperationType,
  parseOperation,
  serializeOperation,
  type TransformOperation,
} from "./TransformTextOperationModel";

interface Props {
  paramsJson: string;
  onChange: (json: string) => void;
}

const serialize = (input: string, operations: TransformOperation[]): string => {
  const next: Record<string, unknown> = {};
  if (input.length > 0) {
    next.input = input;
  }
  if (operations.length > 0) {
    next.operations = operations.map(serializeOperation);
  }
  return Object.keys(next).length > 0 ? JSON.stringify(next, null, 2) : "";
};

export const TransformTextForm = ({ paramsJson, onChange }: Props) => {
  const { t } = useTranslation();
  const parsed = asObject(safeParse(paramsJson));
  const input = typeof parsed.input === "string" ? parsed.input : "";
  const operations = Array.isArray(parsed.operations) ? parsed.operations.map(parseOperation) : [];
  const operationKeys = createOperationKeys(operations);

  const update = (nextInput: string, nextOperations: TransformOperation[]) =>
    onChange(serialize(nextInput, nextOperations));

  const updateOperation = (index: number, patch: Partial<TransformOperation>) => {
    const nextOperations = operations.map((operation, currentIndex) =>
      currentIndex === index ? { ...operation, ...patch } : operation,
    );
    update(input, nextOperations);
  };

  const replaceOperationType = (index: number, type: OperationType) => {
    const nextOperations = operations.map((operation, currentIndex) =>
      currentIndex === index ? getDefaultOperationByType(type) : operation,
    );
    update(input, nextOperations);
  };

  return (
    <div className="space-y-3">
      <div className="space-y-1">
        <Label className="text-xs text-muted-foreground">
          {t("chat.parameters.workflows.dialog.transformTextInput")}
        </Label>
        <Textarea
          className="min-h-[80px] text-xs"
          placeholder={t("chat.parameters.workflows.dialog.transformTextInputPlaceholder")}
          value={input}
          onChange={(event) => update(event.target.value, operations)}
        />
      </div>

      <div className="space-y-2">
        <div className="flex items-center justify-between gap-3">
          <Label className="text-xs text-muted-foreground">
            {t("chat.parameters.workflows.dialog.transformTextOperations")}
          </Label>
          <Button
            type="button"
            size="sm"
            variant="outline"
            className="h-7 text-xs"
            onClick={() => update(input, [...operations, DEFAULT_OPERATION])}
          >
            <Plus className="h-3.5 w-3.5" />
            {t("chat.parameters.workflows.dialog.transformTextAddOperation")}
          </Button>
        </div>

        {operations.length === 0 && (
          <p className="text-xs text-amber-600">{t("chat.parameters.workflows.dialog.transformTextOperationsEmpty")}</p>
        )}

        {operations.map((operation, index) => (
          <OperationCard
            key={operationKeys[index]}
            operation={operation}
            index={index}
            total={operations.length}
            t={t}
            updateOperation={updateOperation}
            replaceOperationType={replaceOperationType}
            moveUp={() => update(input, moveItem(operations, index, index - 1))}
            moveDown={() => update(input, moveItem(operations, index, index + 1))}
            remove={() =>
              update(
                input,
                operations.filter((_, currentIndex) => currentIndex !== index),
              )
            }
          />
        ))}
      </div>
    </div>
  );
};

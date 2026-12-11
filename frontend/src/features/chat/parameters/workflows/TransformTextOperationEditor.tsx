import { ArrowDown, ArrowUp, Trash2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { SelectContent, SelectItem, SelectTrigger, SelectValue, TypedSelect } from "@/components/ui/select";
import type { TranslationFunction } from "@/types/translation";
import { OPERATION_TYPES, type OperationType, type TransformOperation } from "./TransformTextOperationModel";

export type Translate = TranslationFunction;

const OperationFields = ({
  operation,
  index,
  t,
  updateOperation,
}: {
  operation: TransformOperation;
  index: number;
  t: Translate;
  updateOperation: (index: number, patch: Partial<TransformOperation>) => void;
}) => {
  if (operation.type === "take_prefix") {
    return (
      <div className="space-y-1">
        <Label className="text-xs text-muted-foreground">
          {t("chat.parameters.workflows.dialog.transformTextMaxChars")}
        </Label>
        <Input
          type="number"
          min={1}
          step={1}
          className="h-7 text-xs"
          value={typeof operation.max_chars === "number" ? String(operation.max_chars) : ""}
          onChange={(event) =>
            updateOperation(index, {
              max_chars: Math.max(1, Number.parseInt(event.target.value || "1", 10) || 1),
            })
          }
        />
      </div>
    );
  }

  return (
    <>
      <div className="space-y-1">
        <Label className="text-xs text-muted-foreground">
          {t("chat.parameters.workflows.dialog.transformTextPattern")}
        </Label>
        <Input
          className="h-7 text-xs"
          placeholder={t("chat.parameters.workflows.dialog.transformTextPatternPlaceholder")}
          value={operation.pattern ?? ""}
          onChange={(event) => updateOperation(index, { pattern: event.target.value })}
        />
      </div>
      <div className="grid gap-2 md:grid-cols-2">
        <div className="space-y-1">
          <Label className="text-xs text-muted-foreground">
            {t("chat.parameters.workflows.dialog.transformTextFlags")}
          </Label>
          <Input
            className="h-7 text-xs"
            placeholder="g"
            value={operation.flags ?? ""}
            onChange={(event) => updateOperation(index, { flags: event.target.value || undefined })}
          />
        </div>
        {operation.type === "regex_extract" ? (
          <div className="space-y-1">
            <Label className="text-xs text-muted-foreground">
              {t("chat.parameters.workflows.dialog.transformTextGroup")}
            </Label>
            <Input
              type="number"
              min={0}
              step={1}
              className="h-7 text-xs"
              value={typeof operation.group === "number" ? String(operation.group) : ""}
              onChange={(event) =>
                updateOperation(index, {
                  group:
                    event.target.value.trim().length === 0
                      ? undefined
                      : Math.max(0, Number.parseInt(event.target.value, 10) || 0),
                })
              }
            />
          </div>
        ) : (
          <div className="space-y-1">
            <Label className="text-xs text-muted-foreground">
              {t("chat.parameters.workflows.dialog.transformTextReplacement")}
            </Label>
            <Input
              className="h-7 text-xs"
              placeholder={t("chat.parameters.workflows.dialog.transformTextReplacementPlaceholder")}
              value={operation.replacement ?? ""}
              onChange={(event) => updateOperation(index, { replacement: event.target.value })}
            />
          </div>
        )}
      </div>
      {operation.type === "regex_extract" && (
        <div className="space-y-1">
          <Label className="text-xs text-muted-foreground">
            {t("chat.parameters.workflows.dialog.transformTextFallback")}
          </Label>
          <Input
            className="h-7 text-xs"
            value={operation.fallback ?? ""}
            onChange={(event) => updateOperation(index, { fallback: event.target.value || undefined })}
          />
        </div>
      )}
    </>
  );
};

export const OperationCard = ({
  operation,
  index,
  total,
  t,
  updateOperation,
  replaceOperationType,
  moveUp,
  moveDown,
  remove,
}: {
  operation: TransformOperation;
  index: number;
  total: number;
  t: Translate;
  updateOperation: (index: number, patch: Partial<TransformOperation>) => void;
  replaceOperationType: (index: number, type: OperationType) => void;
  moveUp: () => void;
  moveDown: () => void;
  remove: () => void;
}) => (
  <div className="space-y-2 rounded border border-border/70 p-2">
    <div className="flex items-center justify-between gap-2">
      <div className="flex items-center gap-2">
        <span className="text-xs font-medium text-muted-foreground">
          {t("chat.parameters.workflows.dialog.transformTextOperationLabel", { stepNumber: index + 1 })}
        </span>
        <TypedSelect
          allowedValues={OPERATION_TYPES}
          value={operation.type}
          onValueChange={(value) => replaceOperationType(index, value)}
        >
          <SelectTrigger className="h-7 w-40 text-xs">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="regex_extract" className="text-xs">
              regex_extract
            </SelectItem>
            <SelectItem value="regex_replace" className="text-xs">
              regex_replace
            </SelectItem>
            <SelectItem value="take_prefix" className="text-xs">
              take_prefix
            </SelectItem>
          </SelectContent>
        </TypedSelect>
      </div>
      <div className="flex items-center gap-1">
        <Button type="button" size="icon-sm" variant="ghost" disabled={index === 0} onClick={moveUp}>
          <ArrowUp className="h-3.5 w-3.5" />
        </Button>
        <Button type="button" size="icon-sm" variant="ghost" disabled={index === total - 1} onClick={moveDown}>
          <ArrowDown className="h-3.5 w-3.5" />
        </Button>
        <Button type="button" size="icon-sm" variant="destructive" onClick={remove}>
          <Trash2 className="h-3.5 w-3.5" />
        </Button>
      </div>
    </div>
    <OperationFields operation={operation} index={index} t={t} updateOperation={updateOperation} />
  </div>
);

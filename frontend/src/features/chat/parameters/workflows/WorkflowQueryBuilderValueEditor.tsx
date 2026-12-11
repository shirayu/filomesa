import type { ValueEditorProps } from "react-querybuilder";
import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { WHEN_FIELD_VALUE_TYPE, type WhenFieldValueType } from "@/types/workflow/contracts.gen";

export type WhenFieldSpec = {
  path: string;
  value_type: WhenFieldValueType;
  enum_values?: readonly string[];
};

const NULLABLE_VALUE_TYPES = new Set<WhenFieldValueType>([
  WHEN_FIELD_VALUE_TYPE.STRING_OR_NULL,
  WHEN_FIELD_VALUE_TYPE.NUMBER_OR_NULL,
  WHEN_FIELD_VALUE_TYPE.BOOLEAN_OR_NULL,
  WHEN_FIELD_VALUE_TYPE.OBJECT_OR_NULL,
  WHEN_FIELD_VALUE_TYPE.ARRAY_OR_NULL,
]);

const resolveBaseValueType = (valueType: WhenFieldValueType): WhenFieldValueType => {
  if (valueType === WHEN_FIELD_VALUE_TYPE.STRING_OR_NULL) return WHEN_FIELD_VALUE_TYPE.STRING;
  if (valueType === WHEN_FIELD_VALUE_TYPE.NUMBER_OR_NULL) return WHEN_FIELD_VALUE_TYPE.NUMBER;
  if (valueType === WHEN_FIELD_VALUE_TYPE.BOOLEAN_OR_NULL) return WHEN_FIELD_VALUE_TYPE.BOOLEAN;
  if (valueType === WHEN_FIELD_VALUE_TYPE.OBJECT_OR_NULL) return WHEN_FIELD_VALUE_TYPE.OBJECT;
  if (valueType === WHEN_FIELD_VALUE_TYPE.ARRAY_OR_NULL) return WHEN_FIELD_VALUE_TYPE.ARRAY;
  return valueType;
};

const getDefaultValueByType = (
  baseType: WhenFieldValueType,
  enumValues?: readonly string[],
): string | number | boolean | Record<string, unknown> | unknown[] => {
  if (baseType === WHEN_FIELD_VALUE_TYPE.BOOLEAN) return false;
  if (baseType === WHEN_FIELD_VALUE_TYPE.NUMBER) return 0;
  if (baseType === WHEN_FIELD_VALUE_TYPE.OBJECT) return {};
  if (baseType === WHEN_FIELD_VALUE_TYPE.ARRAY) return [];
  if (enumValues && enumValues.length > 0) return enumValues[0];
  return "";
};

interface BaseEditorArgs {
  value: ValueEditorProps["value"];
  handleOnChange: ValueEditorProps["handleOnChange"];
  disabled: ValueEditorProps["disabled"];
  className: ValueEditorProps["className"];
}

const renderTextEditor = ({ value, handleOnChange, disabled, className }: BaseEditorArgs) => (
  <Input
    className={`h-6 px-2 text-xs w-36 ${className ?? ""}`}
    value={value ?? ""}
    disabled={disabled}
    onChange={(e) => handleOnChange(e.target.value)}
  />
);

const renderEnumStringEditor = (
  { value, handleOnChange, disabled, className }: BaseEditorArgs,
  enumValues: readonly string[],
) => {
  const currentValue = typeof value === "string" ? value : "";
  const hasCustomValue = currentValue.length > 0 && !enumValues.includes(currentValue);
  return (
    <Select value={currentValue} onValueChange={handleOnChange} disabled={disabled}>
      <SelectTrigger className={`h-6 px-2 text-xs w-40 ${className ?? ""}`}>
        <SelectValue />
      </SelectTrigger>
      <SelectContent>
        {enumValues.map((enumValue) => (
          <SelectItem key={enumValue} value={enumValue} className="text-xs">
            {enumValue}
          </SelectItem>
        ))}
        {hasCustomValue && (
          <SelectItem value={currentValue} className="text-xs">
            {currentValue}
          </SelectItem>
        )}
      </SelectContent>
    </Select>
  );
};

const renderBooleanEditor = ({ value, handleOnChange, disabled, className }: BaseEditorArgs) => (
  <Select
    value={value === true || value === "true" ? "true" : "false"}
    onValueChange={(next) => handleOnChange(next === "true")}
    disabled={disabled}
  >
    <SelectTrigger className={`h-6 px-2 text-xs w-24 ${className ?? ""}`}>
      <SelectValue />
    </SelectTrigger>
    <SelectContent>
      <SelectItem value="true" className="text-xs">
        true
      </SelectItem>
      <SelectItem value="false" className="text-xs">
        false
      </SelectItem>
    </SelectContent>
  </Select>
);

const renderNumberEditor = ({ value, handleOnChange, disabled, className }: BaseEditorArgs) => {
  const normalized = typeof value === "number" ? String(value) : typeof value === "string" ? value : "";
  return (
    <Input
      type="number"
      className={`h-6 px-2 text-xs w-28 ${className ?? ""}`}
      value={normalized}
      disabled={disabled}
      onChange={(e) => {
        const next = e.target.value;
        if (next.trim() === "") {
          handleOnChange("");
          return;
        }
        const parsed = Number(next);
        handleOnChange(Number.isFinite(parsed) ? parsed : next);
      }}
    />
  );
};

const renderStructuredEditor = (
  { value, handleOnChange, disabled, className }: BaseEditorArgs,
  baseType: WhenFieldValueType,
) => {
  const fallback = baseType === WHEN_FIELD_VALUE_TYPE.ARRAY ? "[]" : "{}";
  const normalized =
    typeof value === "string" ? value : value !== null && typeof value === "object" ? JSON.stringify(value) : fallback;
  return (
    <Input
      className={`h-6 px-2 text-xs w-56 ${className ?? ""}`}
      value={normalized}
      disabled={disabled}
      onChange={(e) => handleOnChange(e.target.value)}
    />
  );
};

const renderBaseEditor = (baseType: WhenFieldValueType, args: BaseEditorArgs, enumValues?: readonly string[]) => {
  if (baseType === WHEN_FIELD_VALUE_TYPE.STRING && enumValues && enumValues.length > 0) {
    return renderEnumStringEditor(args, enumValues);
  }
  if (baseType === WHEN_FIELD_VALUE_TYPE.BOOLEAN) return renderBooleanEditor(args);
  if (baseType === WHEN_FIELD_VALUE_TYPE.NUMBER) return renderNumberEditor(args);
  if (baseType === WHEN_FIELD_VALUE_TYPE.OBJECT || baseType === WHEN_FIELD_VALUE_TYPE.ARRAY) {
    return renderStructuredEditor(args, baseType);
  }
  return renderTextEditor(args);
};

export const createRqbValueEditor = (fieldSpecs: readonly WhenFieldSpec[]) => {
  const fieldSpecByPath = new Map<string, WhenFieldSpec>();
  for (const spec of fieldSpecs) {
    if (!fieldSpecByPath.has(spec.path)) fieldSpecByPath.set(spec.path, spec);
  }

  return ({ field, value, handleOnChange, disabled, className }: ValueEditorProps) => {
    if (typeof field !== "string") {
      return renderTextEditor({ value, handleOnChange, disabled, className });
    }

    const fieldSpec = fieldSpecByPath.get(field);
    const valueType = fieldSpec?.value_type ?? WHEN_FIELD_VALUE_TYPE.STRING;
    const enumValues = fieldSpec?.enum_values;
    const baseType = resolveBaseValueType(valueType);
    const baseEditor = renderBaseEditor(baseType, { value, handleOnChange, disabled, className }, enumValues);

    if (!NULLABLE_VALUE_TYPES.has(valueType)) return baseEditor;

    const isNull = value === null;
    return (
      <div className="flex items-center gap-1">
        <Select
          value={isNull ? "null" : "value"}
          onValueChange={(next) => {
            if (next === "null") {
              handleOnChange(null);
              return;
            }
            if (isNull) handleOnChange(getDefaultValueByType(baseType, enumValues));
          }}
          disabled={disabled}
        >
          <SelectTrigger className="h-6 px-2 text-xs w-20">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="value" className="text-xs">
              value
            </SelectItem>
            <SelectItem value="null" className="text-xs">
              null
            </SelectItem>
          </SelectContent>
        </Select>
        {isNull ? null : baseEditor}
      </div>
    );
  };
};

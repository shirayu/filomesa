import { WORKFLOW_USECASE_ERROR_CODE } from "@/types/workflow/contracts.gen";
import type { WorkflowDefinition, WorkflowEventDefinition } from "./types";
import { WorkflowUseCaseError } from "./usecases.error";

type WorkflowInputs = NonNullable<WorkflowDefinition["inputs"]>;
type WorkflowInput = WorkflowInputs[string];
type WorkflowRowsInput = Extract<WorkflowInput, { type: "rows" }>;
type WorkflowRowColumn = WorkflowRowsInput["columns"][number];
const MAX_WORKFLOW_TEXT_INPUT_LENGTH = 10_000;

const isRecord = (value: unknown): value is Record<string, unknown> =>
  value !== null && typeof value === "object" && !Array.isArray(value);

const invalidInput = (detail: string): WorkflowUseCaseError =>
  new WorkflowUseCaseError(WORKFLOW_USECASE_ERROR_CODE.INVALID, detail);

const isWorkflowInputName = (name: string): boolean => {
  if (name.length === 0 || name[0] < "a" || name[0] > "z") return false;
  return [...name.slice(1)].every(
    (char) => (char >= "a" && char <= "z") || (char >= "0" && char <= "9") || char === "_",
  );
};

const hasLineBreak = (value: string): boolean => value.includes("\n") || value.includes("\r");

const parseVisibleIf = (name: string, value: unknown): { input: string; equals: string } | undefined => {
  if (value === undefined || value === null) return undefined;
  if (!isRecord(value) || typeof value.input !== "string" || typeof value.equals !== "string") {
    throw invalidInput(`inputs.${name}.visible_if is invalid`);
  }
  return { input: value.input, equals: value.equals };
};

const parseSelectOptions = (name: string, value: unknown): Array<{ value: string; label: string }> => {
  if (!Array.isArray(value) || value.length === 0) throw invalidInput(`inputs.${name} select definition is invalid`);
  return value.map((option) => {
    if (
      !isRecord(option) ||
      typeof option.value !== "string" ||
      typeof option.label !== "string" ||
      option.label.length === 0
    ) {
      throw invalidInput(`inputs.${name} select definition is invalid`);
    }
    return { value: option.value, label: option.label };
  });
};

const parseTextInput = (
  name: string,
  input: Record<string, unknown>,
  visible_if: { input: string; equals: string } | undefined,
): WorkflowInput => {
  const type = input.type;
  const maxLength = input.max_length;
  const defaultValue = input.default;
  if (
    (type !== "text" && type !== "textarea") ||
    typeof input.label !== "string" ||
    input.label.length === 0 ||
    typeof maxLength !== "number" ||
    !Number.isInteger(maxLength) ||
    maxLength < 1 ||
    maxLength > MAX_WORKFLOW_TEXT_INPUT_LENGTH ||
    typeof defaultValue !== "string" ||
    defaultValue.length > maxLength ||
    (type === "text" && hasLineBreak(defaultValue))
  ) {
    throw invalidInput(`inputs.${name} text definition is invalid`);
  }
  return {
    type,
    label: input.label,
    default: defaultValue,
    max_length: maxLength,
    ...(visible_if ? { visible_if } : {}),
  };
};

const parseBooleanInput = (
  name: string,
  input: Record<string, unknown>,
  visible_if: { input: string; equals: string } | undefined,
): WorkflowInput => {
  if (typeof input.label !== "string" || input.label.length === 0 || typeof input.default !== "boolean") {
    throw invalidInput(`inputs.${name} boolean definition is invalid`);
  }
  return {
    type: "boolean",
    label: input.label,
    default: input.default,
    ...(visible_if ? { visible_if } : {}),
  };
};

const parseRowsInput = (
  name: string,
  input: Record<string, unknown>,
  label: string,
  visible_if: { input: string; equals: string } | undefined,
): WorkflowInput => {
  const columns = parseRowsColumns(input.columns, name);
  const defaultValue = input.default;
  if (!Array.isArray(defaultValue)) throw invalidInput(`inputs.${name} rows definition is invalid`);
  const names = columns.map((column) => column.name);
  if (new Set(names).size !== names.length) throw invalidInput(`inputs.${name} rows column names must be unique`);
  const normalizedDefault = normalizeRowsValue(defaultValue, names, columns);
  if (!normalizedDefault.valid) throw invalidInput(`inputs.${name} rows default is invalid`);
  return {
    type: "rows",
    label,
    columns,
    default: normalizedDefault.value,
    ...(visible_if ? { visible_if } : {}),
  };
};

const parseRowsColumns = (value: unknown, name: string): WorkflowRowsInput["columns"] => {
  if (!Array.isArray(value) || value.length === 0) throw invalidInput(`inputs.${name} rows definition is invalid`);
  return value.map((column) => {
    if (
      !isRecord(column) ||
      typeof column.name !== "string" ||
      column.name.length === 0 ||
      typeof column.label !== "string" ||
      column.label.length === 0 ||
      (column.required !== undefined && typeof column.required !== "boolean")
    ) {
      throw invalidInput(`inputs.${name} rows definition is invalid`);
    }
    return { name: column.name, label: column.label, required: column.required === true };
  });
};

export const normalizeRowsValue = (
  value: unknown,
  columnNames: readonly string[],
  columns: readonly WorkflowRowColumn[],
): { valid: boolean; value: Array<Record<string, string>> } => {
  if (!Array.isArray(value)) return { valid: false, value: [] };
  const rows: Array<Record<string, string>> = [];
  for (const row of value) {
    const normalized = normalizeStructuredRow(row, columnNames, columns);
    if (normalized === null) return { valid: false, value: [] };
    if (normalized) rows.push(normalized);
  }
  return { valid: true, value: rows };
};

const normalizeStructuredRow = (
  value: unknown,
  columnNames: readonly string[],
  columns: readonly WorkflowRowColumn[],
): Record<string, string> | null | undefined => {
  if (!isRecord(value) || Object.keys(value).some((key) => !columnNames.includes(key))) return null;
  const normalized: Record<string, string> = {};
  for (const column of columns) {
    const name = column.name;
    const cell = value[name];
    if (cell !== undefined && typeof cell !== "string") return null;
    if (typeof cell === "string" && cell.length > 0) normalized[name] = cell;
  }
  if (Object.keys(normalized).length === 0) return undefined;
  if (columns.some((column) => column.required && !normalized[column.name])) return null;
  return normalized;
};

const parseWorkflowInput = (name: string, value: unknown): WorkflowInput => {
  if (!isWorkflowInputName(name) || !isRecord(value)) throw invalidInput(`inputs.${name} is invalid`);
  if (typeof value.label !== "string" || value.label.length === 0) {
    throw invalidInput(`inputs.${name}.label must be non-empty`);
  }
  const visible_if = parseVisibleIf(name, value.visible_if);
  if (value.type === "boolean") return parseBooleanInput(name, value, visible_if);
  if (value.type === "rows") return parseRowsInput(name, value, value.label, visible_if);
  if (value.type !== "select") return parseTextInput(name, value, visible_if);

  const options = parseSelectOptions(name, value.options);
  const defaultValue = value.default;
  const optionValues = options.map((option) => option.value);
  if (
    typeof defaultValue !== "string" ||
    new Set(optionValues).size !== optionValues.length ||
    !optionValues.includes(defaultValue)
  ) {
    throw invalidInput(`inputs.${name} select values are invalid`);
  }
  return { type: "select", label: value.label, default: defaultValue, options, ...(visible_if ? { visible_if } : {}) };
};

const validateInputConditions = (inputs: WorkflowInputs): void => {
  for (const [name, input] of Object.entries(inputs)) {
    const condition = input.visible_if;
    if (!condition) continue;
    const conditionInput = inputs[condition.input];
    if (
      condition.input === name ||
      !conditionInput ||
      conditionInput.type !== "select" ||
      !conditionInput.options.some((option) => option.value === condition.equals)
    ) {
      throw invalidInput(`inputs.${name}.visible_if is invalid`);
    }
  }

  const visiting = new Set<string>();
  const visited = new Set<string>();
  const visit = (name: string): void => {
    if (visiting.has(name)) throw invalidInput("workflow input visible_if conditions must not contain cycles");
    if (visited.has(name)) return;
    visiting.add(name);
    const condition = inputs[name]?.visible_if;
    if (condition) visit(condition.input);
    visiting.delete(name);
    visited.add(name);
  };
  Object.keys(inputs).forEach(visit);
};

export const parseWorkflowInputs = (value: unknown): WorkflowDefinition["inputs"] => {
  if (value === undefined || value === null) return undefined;
  if (!isRecord(value)) throw invalidInput("inputs must be an object");
  const parsed: WorkflowInputs = {};
  for (const [name, inputValue] of Object.entries(value)) parsed[name] = parseWorkflowInput(name, inputValue);
  validateInputConditions(parsed);
  return parsed;
};

const assertInputTemplateString = (value: string, declared: Set<string>): void => {
  for (const expressionValue of getTemplateExpressions(value)) {
    const expression = expressionValue.trim();
    const parts = expression.split(".");
    if (parts[0] !== "inputs") continue;
    if (parts.length !== 2 || !isWorkflowInputName(parts[1])) {
      throw invalidInput("workflow input template reference must be inputs.<name>");
    }
    if (!declared.has(parts[1])) {
      throw invalidInput(`template references undeclared workflow input: ${parts[1]}`);
    }
  }
};

const getTemplateExpressions = (value: string): string[] => {
  const expressions: string[] = [];
  let cursor = 0;
  while (true) {
    const start = value.indexOf("{{", cursor);
    if (start < 0) return expressions;
    const end = value.indexOf("}}", start + 2);
    if (end < 0) return expressions;
    expressions.push(value.slice(start + 2, end));
    cursor = end + 2;
  }
};

const visitInputTemplateReferences = (value: unknown, declared: Set<string>): void => {
  if (typeof value === "string") {
    assertInputTemplateString(value, declared);
    return;
  }
  if (Array.isArray(value)) {
    value.forEach((item) => {
      visitInputTemplateReferences(item, declared);
    });
    return;
  }
  if (isRecord(value)) {
    Object.values(value).forEach((item) => {
      visitInputTemplateReferences(item, declared);
    });
  }
};

export const assertDeclaredInputReferences = (
  events: WorkflowEventDefinition[],
  inputs: WorkflowDefinition["inputs"],
): void => {
  const declared = new Set(Object.keys(inputs ?? {}));
  for (const event of events) {
    for (const step of event.steps) visitInputTemplateReferences(step.params, declared);
  }
};

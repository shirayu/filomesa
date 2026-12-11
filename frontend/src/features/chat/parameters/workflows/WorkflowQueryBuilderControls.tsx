import type {
  ActionProps,
  CombinatorSelectorProps,
  FieldSelectorProps,
  OperatorSelectorProps,
} from "react-querybuilder";
import { Button } from "@/components/ui/button";
import {
  Select,
  SelectContent,
  SelectGroup,
  SelectItem,
  SelectLabel,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { WHEN_FIELD_SPECS_BY_TRIGGER } from "@/types/workflow/contracts.gen";
import { createRqbValueEditor, type WhenFieldSpec } from "./WorkflowQueryBuilderValueEditor";

const RqbActionButton = ({ label, handleOnClick, disabled, className }: ActionProps) => (
  <Button
    type="button"
    variant="outline"
    size="sm"
    className={`h-6 px-2 text-xs ${className ?? ""}`}
    disabled={disabled}
    onClick={(e) => handleOnClick(e)}
  >
    {label}
  </Button>
);

const RqbRemoveButton = ({ label, handleOnClick, disabled, className }: ActionProps) => (
  <Button
    type="button"
    variant="destructive"
    size="sm"
    className={`h-6 px-1.5 text-xs ${className ?? ""}`}
    disabled={disabled}
    onClick={(e) => handleOnClick(e)}
  >
    {label}
  </Button>
);

type RqbSelectorProps = CombinatorSelectorProps | FieldSelectorProps | OperatorSelectorProps;
type Option = { name: string; label: string };
type OptionGroup = { label: string; options: Option[] };
const isOption = (value: unknown): value is { name: string; label: string } =>
  typeof value === "object" &&
  value !== null &&
  "name" in value &&
  "label" in value &&
  typeof value.name === "string" &&
  typeof value.label === "string";
const toOption = (value: unknown): Option | null => (isOption(value) ? { name: value.name, label: value.label } : null);
const toOptionGroup = (value: unknown): OptionGroup | null => {
  if (
    !(
      typeof value === "object" &&
      value !== null &&
      "label" in value &&
      "options" in value &&
      typeof value.label === "string" &&
      Array.isArray(value.options)
    )
  )
    return null;
  const options = value.options.map(toOption).filter((option): option is Option => option !== null);
  return options.length === value.options.length ? { label: value.label, options } : null;
};

const RqbSelector = ({ value, handleOnChange, options, disabled, className }: RqbSelectorProps) => {
  const groupedOptions = options.map(toOptionGroup).filter((group): group is OptionGroup => group !== null);
  const flatOptions = options.map(toOption).filter((option): option is Option => option !== null);
  return (
    <Select value={value} onValueChange={handleOnChange} disabled={disabled}>
      <SelectTrigger className={`h-6 px-2 text-xs w-auto min-w-20 ${className ?? ""}`}>
        <SelectValue />
      </SelectTrigger>
      <SelectContent>
        {groupedOptions.length > 0
          ? groupedOptions.map((group) => (
              <SelectGroup key={group.label}>
                <SelectLabel className="text-xs">{group.label}</SelectLabel>
                {group.options.map((opt) => (
                  <SelectItem key={opt.name} value={opt.name} className="text-xs">
                    {opt.label}
                  </SelectItem>
                ))}
              </SelectGroup>
            ))
          : flatOptions.map((opt) => (
              <SelectItem key={opt.name} value={opt.name} className="text-xs">
                {opt.label}
              </SelectItem>
            ))}
      </SelectContent>
    </Select>
  );
};

const ALL_WHEN_FIELD_SPECS = Object.values(WHEN_FIELD_SPECS_BY_TRIGGER).flat();
const RqbValueEditor = createRqbValueEditor(ALL_WHEN_FIELD_SPECS);

export const RQB_CONTROL_ELEMENTS = {
  addRuleAction: RqbActionButton,
  addGroupAction: RqbActionButton,
  removeRuleAction: RqbRemoveButton,
  removeGroupAction: RqbRemoveButton,
  cloneRuleAction: RqbActionButton,
  cloneGroupAction: RqbActionButton,
  combinatorSelector: RqbSelector,
  fieldSelector: RqbSelector,
  operatorSelector: RqbSelector,
  valueEditor: RqbValueEditor,
};

const toFieldOptions = (specs: readonly WhenFieldSpec[]): Array<{ name: string; label: string }> =>
  specs.map((spec) => ({ name: spec.path, label: spec.path }));

const ALL_WHEN_FIELDS = Array.from(new Map(ALL_WHEN_FIELD_SPECS.map((spec) => [spec.path, spec])).values());

export const resolveWhenFields = (trigger: string): Array<{ name: string; label: string }> => {
  const perTrigger = Object.entries(WHEN_FIELD_SPECS_BY_TRIGGER).find(([key]) => key === trigger)?.[1] ?? [];
  return toFieldOptions(perTrigger.length > 0 ? perTrigger : ALL_WHEN_FIELDS);
};

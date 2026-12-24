import { type FieldValues, get, type Path, type PathValue, type UseFormReturn, useWatch } from "react-hook-form";
import { DefaultValueHint } from "@/components/layout/body";

/**
 * Builds per-field "Default: X / Reset to default" hints for a react-hook-form form.
 * `defaults` must come from generated contract defaults; resetting only edits the input.
 */
export function useDefaultHint<T extends FieldValues>(
  form: Pick<UseFormReturn<T>, "control" | "setValue">,
  defaults: T,
) {
  const currentValues = useWatch({ control: form.control });
  return (name: Path<T>, formatValue?: (value: number) => string, defaultLabel?: string) => {
    // `get` resolves nested names such as "group.field"; a missing default means "not set" (null).
    // react-hook-form ignores `undefined`, so an unset default is applied as an explicit null.
    const resetValue: PathValue<T, Path<T>> = get(defaults, name, null);
    const defaultValue = resetValue;
    const displayDefault =
      typeof defaultValue === "number" || typeof defaultValue === "boolean" || defaultValue === null
        ? defaultValue
        : String(defaultValue);
    return (
      <DefaultValueHint
        defaultValue={displayDefault}
        currentValue={get(currentValues, name)}
        onReset={() => form.setValue(name, resetValue, { shouldDirty: true, shouldValidate: true })}
        formatValue={formatValue}
        defaultLabel={defaultLabel}
      />
    );
  };
}

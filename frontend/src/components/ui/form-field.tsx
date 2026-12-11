import { type ChangeEvent, useContext } from "react";
import {
  type ControllerFieldState,
  type ControllerRenderProps,
  type FieldPathValue,
  type FieldValues,
  type Path,
  type UseControllerProps,
  useController,
} from "react-hook-form";
import { settingsDirtyControlData, settingsDirtyFieldClassName } from "@/components/layout/body";
import { MODAL_FORM_LAYOUT, SURFACE_LAYOUT } from "@/components/layout/layout-tokens";
import { ModalFormContext } from "@/components/layout/modal-body";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { cn } from "@/lib/utils";

interface BaseFormFieldProps<T extends FieldValues, TName extends Path<T>, TTransformedValues = T>
  extends UseControllerProps<T, TName, TTransformedValues> {
  label: string;
  description?: string;
  descriptionClassName?: string;
  className?: string;
  requiredMessage?: string;
  hideErrorMessage?: boolean;
}

type BaseTypedFormControlProps<
  T extends FieldValues,
  TName extends Path<T>,
  TTransformedValues = T,
> = UseControllerProps<T, TName, TTransformedValues> & {
  className?: string;
  dirty?: boolean;
  disabled?: boolean;
  requiredMessage?: string;
};

// `type` is constrained by the field's own value type (FieldPathValue<T, TName>) so that,
// e.g., a zod z.number() field cannot be wired to a "text" input that would submit a raw
// string. This is the compile-time half of the number-input regression fix; the runtime
// half is scripts/check-form-field-number-types.ts.
//
// We test via Extract<..., string|number|boolean> rather than `extends` directly because
// real-world fields are frequently `z.string().nullable().optional()` etc. — a union with
// null/undefined that would never satisfy a plain `extends string` check. Extract keeps the
// check meaningful (does the field admit this primitive at all?) without rejecting optionality.
type AdmitsString<V> = Extract<V, string> extends never ? false : true;
type AdmitsNumber<V> = Extract<V, number> extends never ? false : true;
type AdmitsBoolean<V> = Extract<V, boolean> extends never ? false : true;

interface InputTypedFormControlProps<T extends FieldValues, TName extends Path<T>, TTransformedValues = T>
  extends BaseTypedFormControlProps<T, TName, TTransformedValues> {
  type: AdmitsString<FieldPathValue<T, TName>> extends true ? "text" | "email" | "password" : never;
  placeholder?: string;
  autoComplete?: string;
  normalize?: (value: string) => string | null;
}

interface NumberTypedFormControlProps<T extends FieldValues, TName extends Path<T>, TTransformedValues = T>
  extends BaseTypedFormControlProps<T, TName, TTransformedValues> {
  type: AdmitsNumber<FieldPathValue<T, TName>> extends true ? "number" : never;
  placeholder?: string;
  min?: number;
  max?: number;
  step?: number | "any";
}

interface SelectTypedFormControlProps<T extends FieldValues, TName extends Path<T>, TTransformedValues = T>
  extends BaseTypedFormControlProps<T, TName, TTransformedValues> {
  type: AdmitsString<FieldPathValue<T, TName>> extends true ? "select" : never;
  options: { value: string; label: string }[];
  placeholder?: string;
}

interface CheckboxTypedFormControlProps<T extends FieldValues, TName extends Path<T>, TTransformedValues = T>
  extends BaseTypedFormControlProps<T, TName, TTransformedValues> {
  type: AdmitsBoolean<FieldPathValue<T, TName>> extends true ? "checkbox" : never;
}

type TypedFormControlProps<T extends FieldValues, TName extends Path<T> = Path<T>, TTransformedValues = T> =
  | InputTypedFormControlProps<T, TName, TTransformedValues>
  | NumberTypedFormControlProps<T, TName, TTransformedValues>
  | SelectTypedFormControlProps<T, TName, TTransformedValues>
  | CheckboxTypedFormControlProps<T, TName, TTransformedValues>;

interface InputFormFieldProps<T extends FieldValues, TName extends Path<T>, TTransformedValues = T>
  extends InputTypedFormControlProps<T, TName, TTransformedValues>,
    BaseFormFieldProps<T, TName, TTransformedValues> {}

interface NumberFormFieldProps<T extends FieldValues, TName extends Path<T>, TTransformedValues = T>
  extends NumberTypedFormControlProps<T, TName, TTransformedValues>,
    BaseFormFieldProps<T, TName, TTransformedValues> {}

interface SelectFormFieldProps<T extends FieldValues, TName extends Path<T>, TTransformedValues = T>
  extends SelectTypedFormControlProps<T, TName, TTransformedValues>,
    BaseFormFieldProps<T, TName, TTransformedValues> {}

interface CheckboxFormFieldProps<T extends FieldValues, TName extends Path<T>, TTransformedValues = T>
  extends CheckboxTypedFormControlProps<T, TName, TTransformedValues>,
    BaseFormFieldProps<T, TName, TTransformedValues> {}

type FormFieldProps<T extends FieldValues, TName extends Path<T> = Path<T>, TTransformedValues = T> =
  | InputFormFieldProps<T, TName, TTransformedValues>
  | NumberFormFieldProps<T, TName, TTransformedValues>
  | SelectFormFieldProps<T, TName, TTransformedValues>
  | CheckboxFormFieldProps<T, TName, TTransformedValues>;

function renderNumberTypedFormControl<T extends FieldValues, TName extends Path<T>>(
  props: Pick<NumberTypedFormControlProps<T, TName>, "placeholder" | "min" | "max" | "step" | "disabled">,
  field: ControllerRenderProps<T, TName>,
  controlClassName: string,
  dirtyControlData: ReturnType<typeof settingsDirtyControlData>,
) {
  const placeholder = props.placeholder;
  return (
    <Input
      {...field}
      id={field.name}
      type="number"
      placeholder={placeholder}
      min={props.min}
      max={props.max}
      step={props.step}
      value={field.value ?? ""}
      disabled={props.disabled}
      onChange={(e) => field.onChange(e.target.value === "" ? undefined : Number(e.target.value))}
      className={controlClassName}
      {...dirtyControlData}
    />
  );
}

function isInputTypedFormControl<T extends FieldValues, TName extends Path<T>, TTransformedValues = T>(
  props: TypedFormControlProps<T, TName, TTransformedValues>,
): props is InputTypedFormControlProps<T, TName, TTransformedValues> {
  return props.type === "text" || props.type === "email" || props.type === "password";
}

function isNumberTypedFormControl<T extends FieldValues, TName extends Path<T>, TTransformedValues = T>(
  props: TypedFormControlProps<T, TName, TTransformedValues>,
): props is NumberTypedFormControlProps<T, TName, TTransformedValues> {
  return props.type === "number";
}

function isSelectTypedFormControl<T extends FieldValues, TName extends Path<T>, TTransformedValues = T>(
  props: TypedFormControlProps<T, TName, TTransformedValues>,
): props is SelectTypedFormControlProps<T, TName, TTransformedValues> {
  return props.type === "select";
}

function isCheckboxTypedFormControl<T extends FieldValues, TName extends Path<T>, TTransformedValues = T>(
  props: TypedFormControlProps<T, TName, TTransformedValues>,
): props is CheckboxTypedFormControlProps<T, TName, TTransformedValues> {
  return props.type === "checkbox";
}

function renderTypedFormControl<T extends FieldValues, TName extends Path<T>, TTransformedValues = T>(
  props: TypedFormControlProps<T, TName, TTransformedValues>,
  field: ControllerRenderProps<T, TName>,
  fieldState: ControllerFieldState,
) {
  const { className } = props;
  const isDirty = props.dirty ?? fieldState.isDirty;
  const controlClassName = settingsDirtyFieldClassName(
    isDirty,
    cn(fieldState.error && "border-destructive", className),
  );
  const dirtyControlData = settingsDirtyControlData(isDirty);

  if (isInputTypedFormControl(props)) {
    return (
      <Input
        {...field}
        id={field.name}
        type={props.type}
        placeholder={props.placeholder}
        autoComplete={props.autoComplete}
        disabled={props.disabled}
        className={controlClassName}
        {...dirtyControlData}
      />
    );
  }
  if (isNumberTypedFormControl(props)) {
    return renderNumberTypedFormControl(props, field, controlClassName, dirtyControlData);
  }
  if (isSelectTypedFormControl(props)) {
    return (
      <Select value={field.value || ""} onValueChange={field.onChange}>
        <SelectTrigger id={field.name} className={controlClassName} disabled={props.disabled} {...dirtyControlData}>
          <SelectValue placeholder={props.placeholder} />
        </SelectTrigger>
        <SelectContent>
          {props.options.map((option) => (
            <SelectItem key={option.value} value={option.value}>
              {option.label}
            </SelectItem>
          ))}
        </SelectContent>
      </Select>
    );
  }
  if (isCheckboxTypedFormControl(props)) {
    return (
      <Checkbox
        id={field.name}
        checked={field.value || false}
        onCheckedChange={field.onChange}
        disabled={props.disabled}
        className={controlClassName}
        {...dirtyControlData}
      />
    );
  }
  return null;
}

export function TypedFormControl<T extends FieldValues, TName extends Path<T> = Path<T>, TTransformedValues = T>(
  props: TypedFormControlProps<T, TName, TTransformedValues>,
) {
  const { rules, requiredMessage, ...controllerProps } = props;
  const { field, fieldState } = useController({
    ...controllerProps,
    rules: { ...rules, required: requiredMessage || false },
  });

  return renderTypedFormControl(props, field, fieldState);
}

export function FormField<T extends FieldValues, TName extends Path<T> = Path<T>, TTransformedValues = T>(
  props: FormFieldProps<T, TName, TTransformedValues>,
) {
  const modalFormContext = useContext(ModalFormContext);
  const controlHelpSpacing = modalFormContext.density
    ? MODAL_FORM_LAYOUT[modalFormContext.density].controlHelp
    : undefined;
  const { label, description, descriptionClassName, className, requiredMessage, hideErrorMessage, rules } = props;
  const { field, fieldState } = useController({
    ...props,
    rules: { ...rules, required: requiredMessage || false },
  });
  const required = !!requiredMessage;
  const normalizedField =
    "normalize" in props && props.normalize
      ? {
          ...field,
          onChange: (event: ChangeEvent<HTMLInputElement>) => field.onChange(props.normalize!(event.target.value)),
        }
      : field;

  if (props.type === "checkbox") {
    return (
      <div className={cn("min-w-0 w-full space-y-2", controlHelpSpacing, className)}>
        <div className="flex flex-nowrap items-center gap-3">
          {renderTypedFormControl({ ...props }, normalizedField, fieldState)}
          <Label htmlFor={props.name} className={cn(SURFACE_LAYOUT.settingsField.formKey, "min-w-0")}>
            {label}
            {required && <span className="text-red-500 ml-1">*</span>}
          </Label>
        </div>
        {fieldState.error && !hideErrorMessage && (
          <div className={SURFACE_LAYOUT.settingsField.error} role="alert">
            {fieldState.error.message}
          </div>
        )}
        {description && !(fieldState.error && !hideErrorMessage) && (
          <div className={cn(SURFACE_LAYOUT.settingsField.help, descriptionClassName)}>{description}</div>
        )}
      </div>
    );
  }

  return (
    <div className={cn(SURFACE_LAYOUT.settingsField.formRow, "border-b-0 px-0 py-0", className)}>
      <Label htmlFor={props.name} className={SURFACE_LAYOUT.settingsField.formKey}>
        {label}
        {required && <span className="text-red-500 ml-1">*</span>}
      </Label>
      <div className={cn(SURFACE_LAYOUT.settingsField.formValue, controlHelpSpacing)}>
        {renderTypedFormControl({ ...props }, normalizedField, fieldState)}
        {fieldState.error && !hideErrorMessage && (
          <div className={SURFACE_LAYOUT.settingsField.error} role="alert">
            {fieldState.error.message}
          </div>
        )}
        {description && !(fieldState.error && !hideErrorMessage) && (
          <div className={cn(SURFACE_LAYOUT.settingsField.help, descriptionClassName)}>{description}</div>
        )}
      </div>
    </div>
  );
}

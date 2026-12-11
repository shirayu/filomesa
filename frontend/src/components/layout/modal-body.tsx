import { AlertCircle, FileQuestion, Loader2 } from "lucide-react";
import { createContext, type ReactNode, useContext } from "react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { VISUAL_CATEGORIES, type VisualCategory } from "@/constants/visual-categories";
import { cn } from "@/lib/utils";
import { MODAL_FORM_LAYOUT, type ModalFormDensity, SECTION_HEADING, SURFACE_LAYOUT } from "./layout-tokens";

type ModalActionButtonVariant = "default" | "destructive" | "outline" | "secondary" | "ghost" | "link";

type ModalPrimaryAction = {
  label: ReactNode;
  loadingLabel?: ReactNode;
  loading?: boolean;
  disabled?: boolean;
  type?: "button" | "submit";
  onClick?: () => void;
  variant?: ModalActionButtonVariant;
};

type ModalSecondaryAction = {
  label: ReactNode;
  disabled?: boolean;
  onClick: () => void;
  variant?: ModalActionButtonVariant;
};

type ModalCancelAction = {
  label: ReactNode;
  disabled?: boolean;
  onClick: () => void;
};

type ModalActionsProps = {
  primary: ModalPrimaryAction;
  secondary?: ModalSecondaryAction;
  cancel?: ModalCancelAction;
  busy?: boolean;
  align?: "end" | "between";
  form?: string;
  className?: string;
};

type ModalFormBodyProps = {
  children: ReactNode;
  density?: ModalFormDensity;
  className?: string;
};

type ModalFormSectionProps = {
  children: ReactNode;
  title?: ReactNode;
  className?: string;
};

type ModalReadOnlyFieldProps = {
  id: string;
  label: ReactNode;
  value: ReactNode;
  description?: ReactNode;
  descriptionClassName?: string;
};

type ModalStateProps = {
  children: ReactNode;
  variant: "loading" | "empty" | "error";
  action?: ReactNode;
  density?: "compact" | "standard";
  className?: string;
};

type ActionListProps = {
  children: ReactNode;
  className?: string;
};

type ActionListItemLabel = {
  title: ReactNode;
  description?: ReactNode;
};

type ActionListItemProps = {
  label: ActionListItemLabel;
  leading?: ReactNode;
  meta?: ReactNode;
  action?: ReactNode;
  selected?: boolean;
  disabled?: boolean;
  className?: string;
};

type ModalFormContextValue = {
  category?: VisualCategory;
  density?: ModalFormDensity;
};

export const ModalFormContext = createContext<ModalFormContextValue>({});

const modalStateClassName = {
  loading: "text-muted-foreground",
  empty: "text-muted-foreground",
  error: "text-destructive",
} as const;

const modalStateMinHeightClassName = {
  standard: "min-h-24",
  compact: "min-h-14",
} as const;

export function ModalReadOnlyField({ id, label, value, description, descriptionClassName }: ModalReadOnlyFieldProps) {
  const { density } = useContext(ModalFormContext);
  const controlHelpSpacing = density ? MODAL_FORM_LAYOUT[density].controlHelp : undefined;
  const descriptionReference = description ? `${id}-description` : undefined;

  return (
    <div className={cn(SURFACE_LAYOUT.settingsField.formRow, "border-b-0 px-0 py-0")}>
      <Label htmlFor={id} className={SURFACE_LAYOUT.settingsField.formKey}>
        {label}
      </Label>
      <div className={cn(SURFACE_LAYOUT.settingsField.formValue, controlHelpSpacing)}>
        <Input id={id} value={String(value)} readOnly aria-describedby={descriptionReference} />
        {description ? (
          <div id={descriptionReference} className={cn(SURFACE_LAYOUT.settingsField.help, descriptionClassName)}>
            {description}
          </div>
        ) : null}
      </div>
    </div>
  );
}

export function ModalActions({
  primary,
  secondary,
  cancel,
  busy = primary.loading ?? false,
  align = "end",
  form,
  className,
}: ModalActionsProps) {
  const actionDisabled = busy || primary.disabled;

  return (
    <div
      className={cn(
        "flex min-w-0 flex-col-reverse gap-2 sm:flex-row sm:items-center",
        align === "between" ? "sm:justify-between" : "sm:justify-end",
        className,
      )}
    >
      <div className="flex w-full min-w-0 flex-col-reverse gap-2 sm:w-auto sm:flex-row sm:items-center sm:justify-end">
        {cancel ? (
          <Button
            type="button"
            form={form}
            variant="outline"
            className="w-full sm:w-auto"
            onClick={cancel.onClick}
            disabled={busy || cancel.disabled}
          >
            {cancel.label}
          </Button>
        ) : null}
        {secondary ? (
          <Button
            type="button"
            form={form}
            variant={secondary.variant ?? "outline"}
            className="w-full sm:w-auto"
            onClick={secondary.onClick}
            disabled={busy || secondary.disabled}
          >
            {secondary.label}
          </Button>
        ) : null}
        <Button
          type={primary.type ?? "button"}
          form={form}
          variant={primary.variant ?? "default"}
          className="w-full sm:w-auto"
          onClick={primary.onClick}
          disabled={actionDisabled}
        >
          {primary.loading ? (
            <>
              <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
              {primary.loadingLabel ?? primary.label}
            </>
          ) : (
            primary.label
          )}
        </Button>
      </div>
    </div>
  );
}

export function ModalFormBody({ children, density = "standard", className }: ModalFormBodyProps) {
  const { category } = useContext(ModalFormContext);
  return (
    <ModalFormContext.Provider value={{ category, density }}>
      <div className={cn(MODAL_FORM_LAYOUT[density].body, className)}>{children}</div>
    </ModalFormContext.Provider>
  );
}

export function ModalFormSection({ children, title, className }: ModalFormSectionProps) {
  const { category, density = "standard" } = useContext(ModalFormContext);
  const tone = category ? VISUAL_CATEGORIES[category].tone.surfaceSubtle : undefined;
  return (
    <div className={cn(MODAL_FORM_LAYOUT[density].section, className)}>
      {title ? (
        <h3 className={cn(SECTION_HEADING.h3.container, tone)}>
          <div className={cn(SECTION_HEADING.h3.lead, SECTION_HEADING.h3.text)}>{title}</div>
        </h3>
      ) : null}
      <div className={cn(MODAL_FORM_LAYOUT[density].fields, title && MODAL_FORM_LAYOUT[density].sectionContentIndent)}>
        {children}
      </div>
    </div>
  );
}

export function ModalState({ children, variant, action, density = "standard", className }: ModalStateProps) {
  const role = variant === "error" ? "alert" : "status";
  const Icon = variant === "loading" ? Loader2 : variant === "error" ? AlertCircle : FileQuestion;

  return (
    <div
      role={role}
      className={cn(
        "flex flex-col items-center justify-center gap-2 rounded-md border border-border border-dashed px-4 py-4 text-center text-sm",
        modalStateClassName[variant],
        modalStateMinHeightClassName[density],
        className,
      )}
    >
      <Icon className={cn("h-4 w-4", variant === "loading" && "animate-spin")} aria-hidden="true" />
      <div>{children}</div>
      {action ? <div className="pt-1">{action}</div> : null}
    </div>
  );
}

export function ActionList({ children, className }: ActionListProps) {
  return <div className={cn("space-y-2", className)}>{children}</div>;
}

export function ActionListItem({
  label,
  meta,
  leading,
  action,
  selected = false,
  disabled = false,
  className,
}: ActionListItemProps) {
  return (
    <div
      className={cn(
        "flex items-center gap-3 rounded-md border border-border px-3 py-2 text-sm transition-colors",
        selected ? "border-primary/40 bg-primary/5" : "border-border bg-background",
        !disabled && "hover:bg-muted/60",
        disabled && "opacity-60",
        className,
      )}
      aria-disabled={disabled || undefined}
      data-selected={selected ? "true" : undefined}
    >
      {leading ? <div className="shrink-0">{leading}</div> : null}
      <div className="min-w-0 flex-1">
        <div className="truncate font-medium">{label.title}</div>
        {label.description ? <div className="mt-0.5 text-xs text-muted-foreground">{label.description}</div> : null}
      </div>
      {meta ? <div className="shrink-0 text-xs text-muted-foreground">{meta}</div> : null}
      {action ? <div className="shrink-0">{action}</div> : null}
    </div>
  );
}

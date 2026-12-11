import { Loader2, type LucideIcon } from "lucide-react";
import type { ComponentProps, ReactNode } from "react";
import {
  AlertDialog,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

export type IntentAlertDialogIntent = "info" | "warning" | "destructive";

export interface IntentAlertDialogAction {
  label: string;
  icon?: LucideIcon;
  onClick: () => void;
  variant: NonNullable<ComponentProps<typeof Button>["variant"]>;
  disabled?: boolean;
  loading?: boolean;
  loadingLabel?: string;
}

type IntentAlertDialogState = {
  open: boolean;
  onOpenChange: (open: boolean) => void;
};

type IntentAlertDialogContent = {
  intent: IntentAlertDialogIntent;
  icon: LucideIcon;
  title: string;
  description: ReactNode;
  cancelLabel: string;
};

type IntentAlertDialogActions = {
  primary: IntentAlertDialogAction;
  secondary?: IntentAlertDialogAction;
};

type IntentAlertDialogProps = {
  state: IntentAlertDialogState;
  content: IntentAlertDialogContent;
  actions: IntentAlertDialogActions;
};

const intentClasses: Record<IntentAlertDialogIntent, string> = {
  info: "bg-primary/10 text-primary",
  warning: "bg-amber-500/10 text-amber-600 dark:text-amber-400",
  destructive: "bg-destructive/10 text-destructive",
};

const intentTestIds: Record<IntentAlertDialogIntent, string> = {
  info: "intent-info",
  warning: "intent-warning",
  destructive: "intent-destructive",
};

const ActionButton = ({
  action,
  busy,
  testSelector,
}: {
  action: IntentAlertDialogAction;
  busy: boolean;
  testSelector?: "intent-alert-dialog-primary-action" | "intent-alert-dialog-secondary-action";
}) => {
  const Icon = action.loading ? Loader2 : action.icon;
  return (
    <Button
      type="button"
      variant={action.variant}
      disabled={busy || action.disabled}
      onClick={action.onClick}
      data-testid={testSelector}
    >
      {Icon && <Icon className={cn("h-4 w-4", action.loading && "animate-spin")} aria-hidden="true" />}
      {action.loading ? (action.loadingLabel ?? action.label) : action.label}
    </Button>
  );
};

export const IntentAlertDialog = ({ state, content, actions }: IntentAlertDialogProps) => {
  const { open, onOpenChange } = state;
  const { intent, icon: Icon, title, description, cancelLabel } = content;
  const { primary: primaryAction, secondary: secondaryAction } = actions;
  const busy = Boolean(primaryAction.loading || secondaryAction?.loading);

  return (
    <AlertDialog open={open} onOpenChange={onOpenChange}>
      <AlertDialogContent>
        <AlertDialogHeader>
          <div className="flex items-start gap-3">
            <div
              className={cn("flex h-10 w-10 shrink-0 items-center justify-center rounded-full", intentClasses[intent])}
              data-testid={intentTestIds[intent]}
            >
              <Icon className="h-5 w-5" aria-hidden="true" />
            </div>
            <div className="min-w-0 space-y-2 text-left">
              <AlertDialogTitle>{title}</AlertDialogTitle>
              <AlertDialogDescription asChild>
                <div>{description}</div>
              </AlertDialogDescription>
            </div>
          </div>
        </AlertDialogHeader>
        <AlertDialogFooter>
          <AlertDialogCancel disabled={busy}>{cancelLabel}</AlertDialogCancel>
          {secondaryAction && (
            <ActionButton action={secondaryAction} busy={busy} testSelector="intent-alert-dialog-secondary-action" />
          )}
          <ActionButton action={primaryAction} busy={busy} testSelector="intent-alert-dialog-primary-action" />
        </AlertDialogFooter>
      </AlertDialogContent>
    </AlertDialog>
  );
};

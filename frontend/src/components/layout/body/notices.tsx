import { AlertCircle, CheckCircle2, Info, TriangleAlert } from "lucide-react";
import type { ComponentType, ReactNode } from "react";
import { cn } from "@/lib/utils";

type InlineNoticeVariant = "info" | "warning" | "error" | "success";

type InlineNoticeProps = {
  variant: InlineNoticeVariant;
  children: ReactNode;
  density?: "compact" | "standard";
  title?: ReactNode;
  icon?: ComponentType<{ className?: string }>;
  className?: string;
};

const noticeClassName: Record<InlineNoticeVariant, string> = {
  info: "border-info/30 bg-info/10 text-info-foreground",
  warning:
    "border-amber-300/70 bg-amber-50 text-amber-900 dark:border-amber-700/70 dark:bg-amber-950/25 dark:text-amber-200",
  error: "border-destructive/40 bg-destructive/10 text-destructive",
  success: "border-success/30 bg-success/10 text-success-foreground",
};

const iconClassName: Record<InlineNoticeVariant, string> = {
  info: "text-info",
  warning: "text-amber-600 dark:text-amber-400",
  error: "text-destructive",
  success: "text-success",
};

const defaultIcon: Record<InlineNoticeVariant, ComponentType<{ className?: string }>> = {
  info: Info,
  warning: TriangleAlert,
  error: AlertCircle,
  success: CheckCircle2,
};

const densityClassName = {
  compact: "gap-2 px-2.5 py-2 text-xs",
  standard: "gap-3 px-3 py-3 text-sm",
} as const;

export function InlineNotice({ variant, children, density = "standard", title, icon, className }: InlineNoticeProps) {
  const Icon = icon ?? defaultIcon[variant];

  return (
    <div
      className={cn(
        "flex rounded-md border border-border",
        noticeClassName[variant],
        densityClassName[density],
        className,
      )}
    >
      <Icon className={cn("mt-0.5 h-4 w-4 shrink-0", iconClassName[variant])} aria-hidden="true" />
      <div className="min-w-0 flex-1">
        {title ? <div className="font-medium">{title}</div> : null}
        <div className={cn(title && "mt-1")}>{children}</div>
      </div>
    </div>
  );
}

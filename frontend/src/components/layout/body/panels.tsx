import type { ComponentType, ReactNode } from "react";
import { TableCell, TableRow } from "@/components/ui/table";
import { VISUAL_CATEGORIES, type VisualCategory } from "@/constants/visual-categories";
import { cn } from "@/lib/utils";
import { SECTION_HEADING, type SectionHeadingLevel, SURFACE_LAYOUT } from "../layout-tokens";

type SectionHeadingIcon = {
  component: ComponentType<{ className?: string }>;
  className?: string;
};

type SectionHeadingDetails = {
  description?: ReactNode;
  suffix?: ReactNode;
  titleAttr?: string;
};

export type SectionHeadingProps = {
  level: SectionHeadingLevel;
  children?: ReactNode;
  category?: VisualCategory;
  icon?: SectionHeadingIcon;
  details?: SectionHeadingDetails;
  actions?: ReactNode;
  className?: string;
};

export function SectionHeading({ level, children, category, icon, details, actions, className }: SectionHeadingProps) {
  const tokens = SECTION_HEADING[level];
  const Heading = level;
  const Icon = icon?.component;
  const tone = category ? VISUAL_CATEGORIES[category].tone : undefined;
  const surfaceClassName = tone && (level === "h2" ? tone.surface : level === "h3" ? tone.surfaceSubtle : undefined);

  return (
    <div className={cn(tokens.container, surfaceClassName, className)}>
      <div className={tokens.lead}>
        {Icon ? <Icon className={cn("h-5 w-5 shrink-0", icon.className)} /> : null}
        <div className="min-w-0">
          <div className="flex min-w-0 items-baseline gap-2">
            {children ? (
              <Heading className={tokens.text} title={details?.titleAttr}>
                {children}
              </Heading>
            ) : null}
            {details?.suffix ? <div className="shrink-0">{details.suffix}</div> : null}
          </div>
          {details?.description ? (
            <p className={SURFACE_LAYOUT.pageSection.description}>{details.description}</p>
          ) : null}
        </div>
      </div>
      {actions ? <div className={SURFACE_LAYOUT.pageSection.actions}>{actions}</div> : null}
    </div>
  );
}

export type PageSectionHeaderContent = {
  title?: string;
  description?: string;
  icon?: ComponentType<{ className?: string }>;
  iconClassName?: string;
  category?: VisualCategory;
  actions?: ReactNode;
  headingLevel?: "h2" | "h3";
};

type PageSectionProps = {
  children: ReactNode;
  header?: PageSectionHeaderContent;
  className?: string;
  contentClassName?: string;
};

export function PageSection({ children, header, className, contentClassName }: PageSectionProps) {
  const hasHeader = Boolean(header?.title || header?.description || header?.icon || header?.actions);
  const headingLevel = header?.headingLevel ?? "h2";

  return (
    <section
      className={cn(
        headingLevel === "h3" ? SURFACE_LAYOUT.pageSection.rootCompact : SURFACE_LAYOUT.pageSection.root,
        className,
      )}
    >
      {hasHeader && header ? (
        <SectionHeading
          level={headingLevel}
          category={header.category}
          icon={header.icon ? { component: header.icon, className: header.iconClassName } : undefined}
          details={header.description ? { description: header.description } : undefined}
          actions={header.actions}
        >
          {header.title}
        </SectionHeading>
      ) : null}
      <div className={cn(SURFACE_LAYOUT.pageSection.body, contentClassName)}>{children}</div>
    </section>
  );
}

type PageStateProps = {
  children: ReactNode;
  variant?: "loading" | "error" | "empty";
  className?: string;
};

const pageStateClassName = {
  loading: "text-muted-foreground",
  error: "text-destructive",
  empty: "text-muted-foreground",
} as const;

export function PageState({ children, variant = "empty", className }: PageStateProps) {
  const role = variant === "error" ? "alert" : "status";
  return (
    <div
      role={role}
      className={cn("flex min-h-40 items-center justify-center text-center", pageStateClassName[variant], className)}
    >
      {children}
    </div>
  );
}

type TableStateRowProps = {
  children: ReactNode;
  colSpan: number;
  variant?: "loading" | "error" | "empty";
};

export function TableStateRow({ children, colSpan, variant = "empty" }: TableStateRowProps) {
  return (
    <TableRow>
      <TableCell colSpan={colSpan} className={cn("py-8 text-center", pageStateClassName[variant])}>
        {children}
      </TableCell>
    </TableRow>
  );
}

import { type ComponentType, type CSSProperties, type ReactNode, useEffect, useRef, useState } from "react";
import { cn } from "@/lib/utils";
import { BackLinkButton } from "./BackLinkButton";
import { PAGE_LAYOUT } from "./layout-tokens";

type PageBackLink = {
  to: string;
  label: ReactNode;
};

export type PageHeaderContent = {
  title?: string;
  description?: string;
  icon?: ComponentType<{ className?: string }>;
  iconClassName?: string;
  iconSurfaceClassName?: string;
  headerClassName?: string;
};

type PageContainerProps = {
  children: ReactNode;
  header?: PageHeaderContent;
  actions?: ReactNode;
  backLink?: PageBackLink;
  headerContentAfter?: ReactNode;
  className?: string;
  contentClassName?: string;
};

function PageHeader({
  title,
  description,
  Icon,
  iconClassName,
  iconSurfaceClassName,
  actions,
  headerClassName,
}: {
  title?: string;
  description?: string;
  Icon?: ComponentType<{ className?: string }>;
  iconClassName?: string;
  iconSurfaceClassName?: string;
  actions?: ReactNode;
  headerClassName?: string;
}) {
  return (
    <div className={cn(PAGE_LAYOUT.header.root, headerClassName)}>
      <div className={cn(PAGE_LAYOUT.header.lead, description ? "items-start" : "items-center")}>
        {Icon ? (
          <div className={cn(PAGE_LAYOUT.header.iconSurface, iconSurfaceClassName)}>
            <Icon className={cn("h-5 w-5", iconClassName)} />
          </div>
        ) : null}
        <div className="min-w-0">
          {title ? <h1 className={PAGE_LAYOUT.header.title}>{title}</h1> : null}
          {description ? <p className={cn(PAGE_LAYOUT.header.description, "break-words")}>{description}</p> : null}
        </div>
      </div>
      {actions ? <div className={PAGE_LAYOUT.header.actions}>{actions}</div> : null}
    </div>
  );
}

type PageChromeStyle = CSSProperties & {
  "--page-chrome-offset"?: string;
};

function PageTop({
  backLink,
  children,
  onHeightChange,
}: {
  backLink?: PageBackLink;
  children?: ReactNode;
  onHeightChange: (height: number) => void;
}) {
  const rootRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const root = rootRef.current;
    if (!root) {
      onHeightChange(0);
      return;
    }

    const updateHeight = () => onHeightChange(root.getBoundingClientRect().height);
    updateHeight();

    if (typeof ResizeObserver === "undefined") {
      return;
    }

    const observer = new ResizeObserver(updateHeight);
    observer.observe(root);
    return () => observer.disconnect();
  }, [onHeightChange]);

  if (!backLink && !children) {
    return null;
  }

  return (
    <div ref={rootRef} className={PAGE_LAYOUT.persistent.pageChrome} data-testid="page-chrome">
      <div className={cn(PAGE_LAYOUT.persistent.pageChromeInner, PAGE_LAYOUT.header.group)}>
        {backLink ? <BackLinkButton to={backLink.to}>{backLink.label}</BackLinkButton> : null}
        {children}
      </div>
    </div>
  );
}

export function PageContainer({
  children,
  header,
  actions,
  backLink,
  headerContentAfter,
  className,
  contentClassName,
}: PageContainerProps) {
  const { title, description, icon: Icon, iconClassName, iconSurfaceClassName, headerClassName } = header ?? {};
  const hasHeader = title || description || Icon || actions;
  const [pageChromeHeight, setPageChromeHeight] = useState(0);
  const pageChromeStyle: PageChromeStyle = {
    "--page-chrome-offset": `${pageChromeHeight}px`,
  };

  return (
    <div className={cn("h-full min-w-0 overflow-y-auto", className)} data-testid="page-scroll-container">
      <div className={cn("mx-auto min-w-0 w-full", contentClassName)} style={pageChromeStyle}>
        <PageTop backLink={backLink} onHeightChange={setPageChromeHeight}>
          {hasHeader ? (
            <PageHeader
              title={title}
              description={description}
              Icon={Icon}
              iconClassName={iconClassName}
              iconSurfaceClassName={iconSurfaceClassName}
              actions={actions}
              headerClassName={headerClassName}
            />
          ) : null}
          {headerContentAfter}
        </PageTop>
        <div className={PAGE_LAYOUT.body}>{children}</div>
      </div>
    </div>
  );
}

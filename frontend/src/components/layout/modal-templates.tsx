import type { ComponentType, ReactNode } from "react";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog";
import {
  getRouteDisplayCategory,
  getRouteDisplayIcon,
  getRouteDisplayTone,
  type RouteWithDisplayMeta,
} from "@/constants/route-meta";
import { VISUAL_CATEGORIES, type VisualCategory, type VisualCategoryTone } from "@/constants/visual-categories";
import { cn } from "@/lib/utils";
import { MODAL_LAYOUT } from "./layout-tokens";
import { ModalFormContext } from "./modal-body";

export {
  ActionList,
  ActionListItem,
  ModalActions,
  ModalFormBody,
  ModalFormSection,
  ModalReadOnlyField,
  ModalState,
} from "./modal-body";

export type ModalTemplateWidth = keyof typeof MODAL_LAYOUT.widths;

type ModalTemplateIcon = ComponentType<{ className?: string }>;

type ModalHeadingRoute = {
  route: RouteWithDisplayMeta;
  category?: never;
  icon?: never;
  iconClassName?: never;
  iconSurfaceClassName?: never;
};

type ModalHeadingCategory = {
  route?: never;
  category: VisualCategory;
  icon?: ModalTemplateIcon;
  iconClassName?: string;
  iconSurfaceClassName?: string;
};

type ModalHeadingVisual = ModalHeadingRoute | ModalHeadingCategory;

type ModalTemplateData = {
  width?: ModalTemplateWidth;
  labelledBy?: string;
};

type ModalTemplateState = {
  open: boolean;
};

type ModalTemplateActions = {
  onOpenChange: (open: boolean) => void;
};

type ModalTemplateView = {
  title: ReactNode;
  description?: ReactNode;
  children: ReactNode;
  footer?: ReactNode;
  trigger?: ReactNode;
  className?: string;
  bodyClassName?: string;
};

type ModalTemplateOptions = {
  headerActions?: ReactNode;
};

// lint: props-count-exempt - Stable modal template boundary combines visual identity, dialog lifecycle, and body slots.
type ModalTemplateProps = ModalHeadingVisual &
  ModalTemplateData &
  ModalTemplateState &
  ModalTemplateActions &
  ModalTemplateView &
  ModalTemplateOptions;

type ModalHeadingProps = ModalHeadingVisual & {
  title: ReactNode;
  description?: ReactNode;
  labelledBy?: string;
};

const resolveModalVisual = (visual: ModalHeadingVisual): { Icon: ModalTemplateIcon; tone: VisualCategoryTone } => {
  if (visual.route) {
    return {
      Icon: getRouteDisplayIcon(visual.route),
      tone: getRouteDisplayTone(visual.route),
    };
  }

  const categoryMeta = VISUAL_CATEGORIES[visual.category];
  return {
    Icon: visual.icon ?? categoryMeta.icon,
    tone: {
      ...categoryMeta.tone,
      icon: visual.iconClassName ?? categoryMeta.tone.icon,
      surface: visual.iconSurfaceClassName ?? categoryMeta.tone.surface,
    },
  };
};

const resolveModalCategory = (visual: ModalHeadingVisual): VisualCategory =>
  visual.route ? getRouteDisplayCategory(visual.route) : visual.category;

function ModalHeading({ title, description, labelledBy, ...visual }: ModalHeadingProps) {
  const { Icon, tone } = resolveModalVisual(visual);

  return (
    <div className={cn("flex min-w-0 flex-1 gap-3 text-left", description ? "items-start" : "items-center")}>
      <div
        className={cn(
          "flex h-9 w-9 shrink-0 items-center justify-center rounded-md",
          description ? "mt-0.5" : null,
          tone.surface,
        )}
      >
        <Icon className={cn("h-4 w-4", tone.icon)} aria-hidden="true" />
      </div>
      <div className="min-w-0 flex-1 space-y-1">
        <DialogTitle id={labelledBy}>{title}</DialogTitle>
        {description ? (
          <DialogDescription asChild>
            {typeof description === "string" ? <p>{description}</p> : <div>{description}</div>}
          </DialogDescription>
        ) : null}
      </div>
    </div>
  );
}

function ModalTemplate({
  open,
  onOpenChange,
  title,
  description,
  children,
  footer,
  trigger,
  headerActions,
  className,
  bodyClassName,
  width = "md",
  labelledBy,
  ...visual
}: ModalTemplateProps) {
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      {trigger ? <DialogTrigger asChild>{trigger}</DialogTrigger> : null}
      {/* lint: dialog-purpose - detail */}
      <DialogContent
        className={cn(MODAL_LAYOUT.widths[width], className)}
        headerActions={headerActions}
        aria-labelledby={labelledBy}
      >
        <DialogHeader className="min-h-0 shrink-0">
          <ModalHeading title={title} description={description} labelledBy={labelledBy} {...visual} />
        </DialogHeader>
        <div
          className={cn("min-h-0 min-w-0 flex-auto overflow-y-auto pb-px", bodyClassName)}
          data-modal-body
          data-testid="modal-body"
        >
          <ModalFormContext.Provider value={{ category: resolveModalCategory(visual) }}>
            {children}
          </ModalFormContext.Provider>
        </div>
        {footer ? (
          <div className="min-h-0 shrink-0 border-t border-border/60 pt-4" data-modal-footer data-testid="modal-footer">
            {footer}
          </div>
        ) : null}
      </DialogContent>
    </Dialog>
  );
}

export function DetailModalTemplate(props: ModalTemplateProps) {
  return <ModalTemplate {...props} width={props.width ?? "md"} />;
}

export function FormModalTemplate(props: ModalTemplateProps) {
  return <ModalTemplate {...props} width={props.width ?? "md"} />;
}

export function PickerModalTemplate(props: ModalTemplateProps) {
  return <ModalTemplate {...props} width={props.width ?? "lg"} />;
}

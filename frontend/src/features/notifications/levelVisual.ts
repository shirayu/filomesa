import { AlertTriangle, CheckCircle2, Info, type LucideIcon, XCircle } from "lucide-react";
import { NOTIFICATION_LEVEL, type NotificationLevel } from "@/types/notifications";

export interface NotificationLevelVisual {
  icon: LucideIcon;
  /** Text/icon color class, driven by the shared --success/--warning/--info/--destructive design tokens. */
  textClassName: string;
  /** Background surface class for badges/toasts, driven by the same design tokens. */
  surfaceClassName: string;
  /** Selected-state classes for filter/toggle buttons. */
  activeClassName: string;
}

const LEVEL_VISUALS: Record<NotificationLevel, NotificationLevelVisual> = {
  [NOTIFICATION_LEVEL.SUCCESS]: {
    icon: CheckCircle2,
    textClassName: "text-success-foreground",
    surfaceClassName: "bg-success text-success-foreground",
    activeClassName: "bg-success text-success-foreground border-success-foreground/30",
  },
  [NOTIFICATION_LEVEL.INFO]: {
    icon: Info,
    textClassName: "text-info-foreground",
    surfaceClassName: "bg-info text-info-foreground",
    activeClassName: "bg-info text-info-foreground border-info-foreground/30",
  },
  [NOTIFICATION_LEVEL.WARNING]: {
    icon: AlertTriangle,
    textClassName: "text-warning-foreground",
    surfaceClassName: "bg-warning text-warning-foreground",
    activeClassName: "bg-warning text-warning-foreground border-warning-foreground/30",
  },
  [NOTIFICATION_LEVEL.ERROR]: {
    icon: XCircle,
    textClassName: "text-destructive-foreground",
    surfaceClassName: "bg-destructive text-destructive-foreground",
    activeClassName: "bg-destructive text-destructive-foreground border-destructive-foreground/30",
  },
};

export const getNotificationLevelVisual = (level: NotificationLevel): NotificationLevelVisual => LEVEL_VISUALS[level];

import {
  Activity,
  Bell,
  BrainCircuit,
  Compass,
  Database,
  History,
  Images,
  Info,
  Keyboard,
  MessageSquare,
  Palette,
  PenLine,
  Settings,
  ShieldCheck,
  UserRound,
} from "lucide-react";
import type { ComponentType } from "react";

export type VisualCategory =
  | "chat"
  | "history"
  | "models"
  | "media"
  | "access"
  | "operations"
  | "information"
  | "settings"
  | "settingsAccount"
  | "settingsData"
  | "settingsExperience"
  | "settingsRuntime"
  | "shortcutsComposing"
  | "shortcutsNavigation"
  | "shortcutsGeneral";

export interface VisualCategoryTone {
  surface: string;
  surfaceSubtle: string;
  icon: string;
  borderHover: string;
  focusRing: string;
  softText: string;
}

export interface VisualCategoryMeta {
  icon: ComponentType<{ className?: string }>;
  tone: VisualCategoryTone;
  label: string;
}

export const VISUAL_CATEGORIES = {
  chat: {
    icon: MessageSquare,
    label: "Chat and message composition",
    tone: {
      surface: "bg-sky-100 dark:bg-sky-950",
      surfaceSubtle: "bg-sky-50 dark:bg-sky-950/40",
      icon: "text-sky-600 dark:text-sky-400",
      borderHover: "hover:border-sky-300 dark:hover:border-sky-700",
      focusRing: "focus-visible:ring-sky-500/40",
      softText: "text-sky-700 dark:text-sky-300",
    },
  },
  history: {
    icon: History,
    label: "History and past activity",
    tone: {
      surface: "bg-indigo-100 dark:bg-indigo-950",
      surfaceSubtle: "bg-indigo-50 dark:bg-indigo-950/40",
      icon: "text-indigo-600 dark:text-indigo-400",
      borderHover: "hover:border-indigo-300 dark:hover:border-indigo-700",
      focusRing: "focus-visible:ring-indigo-500/40",
      softText: "text-indigo-700 dark:text-indigo-300",
    },
  },
  models: {
    icon: BrainCircuit,
    label: "Models, providers, and model metadata",
    tone: {
      surface: "bg-violet-100 dark:bg-violet-950",
      surfaceSubtle: "bg-violet-50 dark:bg-violet-950/40",
      icon: "text-violet-600 dark:text-violet-400",
      borderHover: "hover:border-violet-300 dark:hover:border-violet-700",
      focusRing: "focus-visible:ring-violet-500/40",
      softText: "text-violet-700 dark:text-violet-300",
    },
  },
  media: {
    icon: Images,
    label: "Media, uploads, storage, and scan operations",
    tone: {
      surface: "bg-emerald-100 dark:bg-emerald-950",
      surfaceSubtle: "bg-emerald-50 dark:bg-emerald-950/40",
      icon: "text-emerald-600 dark:text-emerald-400",
      borderHover: "hover:border-emerald-300 dark:hover:border-emerald-700",
      focusRing: "focus-visible:ring-emerald-500/40",
      softText: "text-emerald-700 dark:text-emerald-300",
    },
  },
  access: {
    icon: ShieldCheck,
    label: "Users, keys, tokens, and permissions",
    tone: {
      surface: "bg-blue-100 dark:bg-blue-950",
      surfaceSubtle: "bg-blue-50 dark:bg-blue-950/40",
      icon: "text-blue-600 dark:text-blue-400",
      borderHover: "hover:border-blue-300 dark:hover:border-blue-700",
      focusRing: "focus-visible:ring-blue-500/40",
      softText: "text-blue-700 dark:text-blue-300",
    },
  },
  operations: {
    icon: Activity,
    label: "Runtime information, logging, and operations",
    tone: {
      surface: "bg-amber-100 dark:bg-amber-950",
      surfaceSubtle: "bg-amber-50 dark:bg-amber-950/40",
      icon: "text-amber-600 dark:text-amber-400",
      borderHover: "hover:border-amber-300 dark:hover:border-amber-700",
      focusRing: "focus-visible:ring-amber-500/40",
      softText: "text-amber-700 dark:text-amber-300",
    },
  },
  information: {
    icon: Info,
    label: "Read-only server and system information",
    tone: {
      surface: "bg-slate-100 dark:bg-slate-800",
      surfaceSubtle: "bg-slate-50 dark:bg-slate-800/40",
      icon: "text-slate-600 dark:text-slate-400",
      borderHover: "hover:border-slate-300 dark:hover:border-slate-600",
      focusRing: "focus-visible:ring-slate-500/40",
      softText: "text-slate-700 dark:text-slate-300",
    },
  },
  settings: {
    icon: Settings,
    label: "Personal settings",
    tone: {
      surface: "bg-cyan-100 dark:bg-cyan-950",
      surfaceSubtle: "bg-cyan-50 dark:bg-cyan-950/40",
      icon: "text-cyan-600 dark:text-cyan-400",
      borderHover: "hover:border-cyan-300 dark:hover:border-cyan-700",
      focusRing: "focus-visible:ring-cyan-500/40",
      softText: "text-cyan-700 dark:text-cyan-300",
    },
  },
  settingsAccount: {
    icon: UserRound,
    label: "Account settings",
    tone: {
      surface: "bg-teal-100 dark:bg-teal-950",
      surfaceSubtle: "bg-teal-50 dark:bg-teal-950/40",
      icon: "text-teal-600 dark:text-teal-400",
      borderHover: "hover:border-teal-300 dark:hover:border-teal-700",
      focusRing: "focus-visible:ring-teal-500/40",
      softText: "text-teal-700 dark:text-teal-300",
    },
  },
  settingsData: {
    icon: Database,
    label: "Data export and import settings",
    tone: {
      surface: "bg-pink-100 dark:bg-pink-950",
      surfaceSubtle: "bg-pink-50 dark:bg-pink-950/40",
      icon: "text-pink-600 dark:text-pink-400",
      borderHover: "hover:border-pink-300 dark:hover:border-pink-700",
      focusRing: "focus-visible:ring-pink-500/40",
      softText: "text-pink-700 dark:text-pink-300",
    },
  },
  settingsExperience: {
    icon: Palette,
    label: "Display, chat, and attachment experience settings",
    tone: {
      surface: "bg-fuchsia-100 dark:bg-fuchsia-950",
      surfaceSubtle: "bg-fuchsia-50 dark:bg-fuchsia-950/40",
      icon: "text-fuchsia-600 dark:text-fuchsia-400",
      borderHover: "hover:border-fuchsia-300 dark:hover:border-fuchsia-700",
      focusRing: "focus-visible:ring-fuchsia-500/40",
      softText: "text-fuchsia-700 dark:text-fuchsia-300",
    },
  },
  settingsRuntime: {
    icon: Bell,
    label: "Runtime and notification settings",
    tone: {
      surface: "bg-orange-100 dark:bg-orange-950",
      surfaceSubtle: "bg-orange-50 dark:bg-orange-950/40",
      icon: "text-orange-600 dark:text-orange-400",
      borderHover: "hover:border-orange-300 dark:hover:border-orange-700",
      focusRing: "focus-visible:ring-orange-500/40",
      softText: "text-orange-700 dark:text-orange-300",
    },
  },
  shortcutsComposing: {
    icon: PenLine,
    label: "Keyboard shortcuts for composing messages",
    tone: {
      surface: "bg-rose-100 dark:bg-rose-950",
      surfaceSubtle: "bg-rose-50 dark:bg-rose-950/40",
      icon: "text-rose-600 dark:text-rose-400",
      borderHover: "hover:border-rose-300 dark:hover:border-rose-700",
      focusRing: "focus-visible:ring-rose-500/40",
      softText: "text-rose-700 dark:text-rose-300",
    },
  },
  shortcutsNavigation: {
    icon: Compass,
    label: "Keyboard shortcuts for navigation and search",
    tone: {
      surface: "bg-lime-100 dark:bg-lime-950",
      surfaceSubtle: "bg-lime-50 dark:bg-lime-950/40",
      icon: "text-lime-600 dark:text-lime-400",
      borderHover: "hover:border-lime-300 dark:hover:border-lime-700",
      focusRing: "focus-visible:ring-lime-500/40",
      softText: "text-lime-700 dark:text-lime-300",
    },
  },
  shortcutsGeneral: {
    icon: Keyboard,
    label: "General keyboard shortcuts",
    tone: {
      surface: "bg-slate-100 dark:bg-slate-800",
      surfaceSubtle: "bg-slate-50 dark:bg-slate-800/40",
      icon: "text-slate-600 dark:text-slate-400",
      borderHover: "hover:border-slate-300 dark:hover:border-slate-600",
      focusRing: "focus-visible:ring-slate-500/40",
      softText: "text-slate-700 dark:text-slate-300",
    },
  },
} as const satisfies Record<VisualCategory, VisualCategoryMeta>;

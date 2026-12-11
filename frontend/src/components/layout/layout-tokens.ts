import { cn } from "@/lib/utils";

const settingsFieldRowBase = "min-w-0 w-full border-b border-border/55 px-1 py-3 transition-colors last:border-b-0";

export const VIEWPORT_LAYOUT = {
  application: "app-viewport h-app",
  minimum: "app-viewport min-h-app",
  mobileHeader:
    "sticky top-0 z-30 -mt-[var(--safe-area-inset-top)] flex min-h-12 shrink-0 items-center gap-2 border-b border-border/70 bg-background/95 px-3 pb-1 pt-[var(--safe-area-inset-top)] backdrop-blur md:hidden",
} as const;

export type SectionHeadingLevel = "h2" | "h3" | "h4";

export const SECTION_HEADING = {
  h2: {
    container: cn("flex min-w-0 flex-wrap items-center justify-between gap-3 rounded-md px-3 py-2", "bg-muted/40"),
    lead: "flex min-w-0 items-center gap-2",
    text: "text-lg font-semibold tracking-tight",
  },
  h3: {
    container: cn("flex min-w-0 flex-wrap items-center justify-between gap-2 rounded-md px-2 py-1.5", "bg-muted/20"),
    lead: "flex min-w-0 items-center gap-2",
    text: "text-base font-semibold",
  },
  h4: {
    container: "flex min-w-0 flex-wrap items-center justify-between gap-2",
    lead: "flex min-w-0 items-center gap-2",
    text: "text-sm font-medium text-muted-foreground",
  },
} as const satisfies Record<SectionHeadingLevel, { container: string; lead: string; text: string }>;

export const PAGE_LAYOUT = {
  base: "container mx-auto min-w-0 space-y-6 px-4 py-5 sm:px-5 lg:px-6",
  widths: {
    content: "max-w-7xl",
    detail: "max-w-4xl",
    readable: "max-w-3xl",
  },
  header: {
    group: "space-y-2",
    root: "flex min-w-0 flex-col gap-3 lg:flex-row lg:items-start lg:justify-between",
    lead: "flex min-w-0 gap-3",
    iconSurface: "mt-0.5 flex h-9 w-9 shrink-0 items-center justify-center rounded-md",
    title: "text-2xl font-semibold tracking-tight",
    description: "mt-0.5 text-sm text-muted-foreground",
    actions: "flex w-full min-w-0 shrink-0 flex-wrap items-center gap-2 lg:w-auto",
  },
  persistent: {
    pageChrome:
      "sticky top-0 z-20 -mx-4 -mt-5 min-w-0 border-b border-border/70 bg-background/95 px-4 py-4 backdrop-blur sm:-mx-5 sm:px-5 lg:-mx-6 lg:px-6",
    pageChromeInner: "space-y-2",
    settingsActions: "flex min-w-0 flex-wrap items-center justify-end gap-2",
  },
  body: "space-y-6",
  section: "space-y-6",
} as const;

export const MODAL_LAYOUT = {
  widths: {
    sm: "sm:max-w-md",
    md: "sm:max-w-lg",
    lg: "sm:max-w-2xl",
    xl: "w-[min(96vw,72rem)] max-w-none",
    full: "h-[85vh] w-[min(96vw,90rem)] max-w-none",
  },
} as const;

export type ModalFormDensity = "standard" | "compact";

export const MODAL_FORM_LAYOUT = {
  standard: {
    body: "space-y-4",
    section: "space-y-3",
    sectionContentIndent: "pl-4",
    fields: "space-y-4",
    controlHelp: "space-y-2",
  },
  compact: {
    body: "space-y-3",
    section: "space-y-2",
    sectionContentIndent: "pl-4",
    fields: "space-y-3",
    controlHelp: "space-y-1.5",
  },
} as const satisfies Record<
  ModalFormDensity,
  Record<"body" | "section" | "sectionContentIndent" | "fields" | "controlHelp", string>
>;

export type TableResponsiveMode = (typeof TABLE_LAYOUT.responsiveModes)[number];

export const TABLE_LAYOUT = {
  responsiveModes: ["fit", "adaptive", "scroll"] as const,
  defaultResponsiveMode: "scroll" as const,
  modes: {
    fit: {
      container: "",
      table: "table-fixed min-w-0",
    },
    adaptive: {
      container: "",
      table: "table-fixed min-w-0",
    },
    scroll: {
      container: "overflow-x-auto",
      table: "min-w-max",
    },
  },
  stickyHeader:
    "[&_th]:sticky [&_th]:top-[var(--page-chrome-offset,0px)] [&_th]:z-10 [&_th]:border-b [&_th]:border-border [&_th]:bg-muted [&_th]:shadow-sm",
} as const;

export const SURFACE_LAYOUT = {
  panel: {
    root: "min-w-0 overflow-hidden border-border/70 shadow-none",
    header:
      "flex min-w-0 flex-col gap-3 space-y-0 border-b border-border/60 bg-muted/20 px-4 py-3 sm:flex-row sm:items-center sm:justify-between",
    headerLead: "flex min-w-0 items-center gap-3",
    title: "truncate text-base font-semibold",
    description: "mt-0.5 text-sm text-muted-foreground",
    actions: "flex min-w-0 shrink-0 flex-wrap items-center gap-2",
    body: "min-w-0 p-4",
  },
  pageSection: {
    root: "min-w-0 space-y-5",
    rootCompact: "min-w-0 space-y-3 pl-4",
    headerLead: "flex min-w-0 items-center gap-2",
    description: "mt-1 text-sm leading-6 text-muted-foreground",
    actions: "flex min-w-0 shrink-0 flex-wrap items-center gap-2",
    body: "min-w-0",
  },
  detailTable: {
    container: "min-w-0 overflow-hidden rounded-md border border-border/70",
    table: "[&_th]:h-10 [&_th]:px-3 [&_th]:py-2 [&_td]:px-3 [&_td]:py-2",
    label: "w-1/2 break-words font-semibold leading-6 text-muted-foreground",
    value: "min-w-0 break-words text-left text-sm leading-6 text-foreground",
  },
  detailGroup: {
    root: "min-w-0 space-y-4",
    group: "min-w-0 space-y-2",
    item: "min-w-0 space-y-2",
  },
  listCard: {
    root: "border-border/70 shadow-none transition-colors hover:bg-accent/40",
    body: "p-4",
  },
  settingsSubgroup: {
    root: "space-y-2 border-l border-border/60 pl-3",
    header: "flex min-w-0 items-start gap-2",
    accent: "mt-2 h-2 w-2 shrink-0 rounded-full bg-muted-foreground/50",
    heading: "min-w-0",
    title: "text-sm font-medium leading-6 text-foreground",
    description: "mt-0.5 text-sm leading-6 text-muted-foreground",
    body: "space-y-0",
  },
  settingsField: {
    row: cn(settingsFieldRowBase, "focus-within:bg-muted/30"),
    rowInline: cn("flex flex-nowrap items-center gap-3", settingsFieldRowBase, "focus-within:bg-muted/30"),
    rowSwitch: cn("flex items-start justify-between gap-4", settingsFieldRowBase, "focus-within:bg-muted/30"),
    formRow: cn(
      "grid gap-2",
      settingsFieldRowBase,
      "focus-within:bg-muted/30 sm:grid-cols-[minmax(10rem,14rem)_minmax(0,1fr)] sm:items-start sm:gap-4",
    ),
    formKey: "text-sm font-semibold leading-6 text-foreground",
    formValue: "min-w-0 space-y-2",
    control: "w-full max-w-2xl",
    controlWithAside: "flex flex-wrap items-center gap-x-3 gap-y-1",
    aside: "text-sm leading-6 text-muted-foreground",
    numericControl: "w-40",
    selectControl: "w-full sm:w-64",
    help: "max-w-2xl text-sm leading-6 text-muted-foreground",
    helpDestructive: "text-destructive",
    error: "text-sm leading-6 text-destructive",
    readOnlyRow: cn(
      "grid gap-2",
      settingsFieldRowBase,
      "sm:grid-cols-[minmax(10rem,15rem)_minmax(0,1fr)] sm:items-start",
    ),
    label: "min-w-0 text-sm font-semibold leading-6 text-muted-foreground",
    value: "min-w-0 break-words text-sm leading-6 text-foreground sm:justify-self-start",
    scalarValue: "inline-flex min-h-7 max-w-full items-center break-all font-mono text-xs leading-6 text-foreground",
    pendingValue: "flex min-w-0 flex-col items-start gap-1 text-sm leading-6",
  },
  table: {
    stickyHeader: TABLE_LAYOUT.stickyHeader,
  },
} as const;

export const NAVIGATION_LAYOUT = {
  backLink: "w-fit px-2 text-muted-foreground hover:text-foreground",
} as const;

export const DASHBOARD_LAYOUT = {
  shortcutGrid: {
    compact: "grid gap-2 sm:grid-cols-2 md:grid-cols-3 lg:grid-cols-4",
    standard: "grid gap-3 md:grid-cols-2 xl:grid-cols-3",
  },
  groupList: {
    root: "space-y-4",
    groups: "grid gap-4",
    heading: "mb-2.5 flex flex-wrap items-baseline gap-x-2 gap-y-1",
    title: "text-sm font-semibold text-foreground",
    description: "text-xs text-muted-foreground",
  },
  shortcutCard: {
    root: "group flex h-full items-center gap-3 rounded-lg border border-border/70 bg-card outline-none transition-all duration-200 ease-in-out",
    focus: "focus-visible:border-ring focus-visible:ring-2 focus-visible:ring-offset-2",
    compact: "p-3.5 hover:-translate-y-0.5 hover:bg-accent/35",
    standard: "p-4 hover:bg-accent/25",
    iconSurface:
      "flex shrink-0 items-center justify-center rounded-md transition-transform duration-200 group-hover:scale-110",
    title: "text-sm font-medium leading-tight",
    arrow: "text-muted-foreground transition-all duration-200 group-hover:translate-x-0 group-hover:opacity-100",
  },
} as const;

import { useTranslation } from "react-i18next";
import { VIEWPORT_LAYOUT } from "./layout-tokens";

export function MainLayoutLoading() {
  const { t } = useTranslation();

  return (
    <div className={`${VIEWPORT_LAYOUT.application} flex flex-col bg-background`} aria-busy="true">
      <div role="status" className="sr-only">
        {t("common.states.loading")}
      </div>
      <div className="h-12 shrink-0 border-b border-border/70 px-4 py-3 md:hidden">
        <div className="h-5 w-32 animate-pulse rounded bg-muted" />
      </div>
      <div className="flex min-h-0 flex-1">
        <aside className="hidden w-64 shrink-0 border-r border-border/70 p-4 md:block" aria-hidden="true">
          <div className="h-8 w-3/4 animate-pulse rounded bg-muted" />
          <div className="mt-8 space-y-3">
            <div className="h-8 animate-pulse rounded bg-muted/70" />
            <div className="h-8 animate-pulse rounded bg-muted/70" />
            <div className="h-8 animate-pulse rounded bg-muted/70" />
          </div>
        </aside>
        <main className="min-w-0 flex-1 p-6" aria-hidden="true">
          <div className="h-8 w-1/3 animate-pulse rounded bg-muted" />
          <div className="mt-6 h-24 animate-pulse rounded bg-muted/50" />
        </main>
      </div>
    </div>
  );
}

export function RoutePageLoading() {
  const { t } = useTranslation();

  return (
    <div className="flex h-full min-h-0 items-center justify-center bg-background" aria-busy="true">
      <div role="status" className="text-muted-foreground">
        {t("common.states.loading")}
      </div>
    </div>
  );
}

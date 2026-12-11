import { Search } from "lucide-react";
import { useMemo } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router";
import { ScrollArea } from "@/components/ui/scroll-area";
import { useAuth } from "@/hooks/auth/useAuth";
import { matchSettingsSearchEntries, type SettingsSearchEntry } from "./settings-search-index";

interface SettingsSearchTabProps {
  query: string;
  onNavigateToResult: () => void;
}

const buildBreadcrumb = (entry: SettingsSearchEntry, t: (key: string) => string): string | undefined => {
  const breadcrumbKeys = entry.breadcrumbKeys ?? [];
  if (breadcrumbKeys.length === 0) return undefined;
  // Named `labelKey` (not `key`) so the i18n-keys checker's dynamic-key property correlation
  // (keyed by exact property name) resolves against SettingsSearchEntry.labelKey's registered
  // literal usages.
  return breadcrumbKeys.map((labelKey) => t(labelKey)).join(" / ");
};

export const SettingsSearchTab = ({ query, onNavigateToResult }: SettingsSearchTabProps) => {
  const { t } = useTranslation();
  const { user } = useAuth();
  const isAdmin = user?.role === "admin";

  const entries = useMemo(() => matchSettingsSearchEntries({ query, isAdmin, t }), [query, isAdmin, t]);

  if (entries.length === 0) {
    return (
      <div className="flex h-[420px] flex-col items-center justify-center text-center text-muted-foreground">
        <Search className="mb-3 h-10 w-10" aria-hidden="true" />
        <p className="text-sm">{t("globalSearch.search.noResults")}</p>
      </div>
    );
  }

  return (
    <ScrollArea className="h-[420px]">
      <div className="space-y-2" data-testid="global-search-settings-results">
        {entries.map((entry) => {
          const breadcrumb = buildBreadcrumb(entry, t);
          const label = t(entry.labelKey);
          return (
            <Link
              key={entry.id}
              to={entry.route}
              onClick={onNavigateToResult}
              className="block w-full rounded-md p-3 text-left transition-colors hover:bg-accent"
            >
              <div className="text-sm font-medium">
                {breadcrumb ? t("globalSearch.settingsResult.breadcrumb", { breadcrumb, label }) : label}
              </div>
            </Link>
          );
        })}
      </div>
    </ScrollArea>
  );
};

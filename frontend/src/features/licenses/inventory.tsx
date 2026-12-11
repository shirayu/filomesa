import { useMemo, useState } from "react";
import { useTranslation } from "react-i18next";
import { z } from "zod";
import { PageState } from "@/components/layout/body";
import { Button } from "@/components/ui/button";
import { LicenseDetailsModal } from "./detail-modal";

function isLowercaseHexDigest(value: string): boolean {
  for (const character of value) {
    const code = character.charCodeAt(0);
    if (!((code >= 48 && code <= 57) || (code >= 97 && code <= 102))) return false;
  }
  return true;
}

export const LicenseInventorySchema = z
  .object({
    schema_version: z.literal(1),
    entries: z.array(
      z.object({
        ecosystem: z.string().min(1),
        name: z.string().min(1),
        version: z.string().min(1),
        license: z.string().min(1),
        license_text_sha256: z.string().length(64).refine(isLowercaseHexDigest).nullable(),
        reference_url: z.string().url().nullable(),
        license_text_source: z.string().min(1),
        origins: z.array(z.string().min(1)),
        frontend_bundles: z.array(z.string().min(1)),
      }),
    ),
    license_texts: z.record(z.string().length(64).refine(isLowercaseHexDigest), z.string().min(1)),
  })
  .superRefine((inventory, context) => {
    for (const [index, entry] of inventory.entries.entries()) {
      if (entry.license_text_sha256 && !inventory.license_texts[entry.license_text_sha256]) {
        context.addIssue({
          code: "custom",
          path: ["entries", index, "license_text_sha256"],
          message: "license text reference is missing",
        });
      }
    }
  });

export type LicenseInventory = z.infer<typeof LicenseInventorySchema>;
export type LicenseEntry = LicenseInventory["entries"][number];
type SortableLicenseField = "name" | "ecosystem" | "version" | "license";
type SortState = { field: SortableLicenseField; direction: "ascending" | "descending" };

function LicenseEntryRow({
  entry,
  onOpenDetails,
}: {
  entry: LicenseEntry;
  onOpenDetails: (entry: LicenseEntry) => void;
}) {
  return (
    <tr className="border-t border-border/70 align-top first:border-t-0">
      <th scope="row" className="min-w-40 px-3 py-2 text-left">
        <Button
          variant="link"
          className="h-auto whitespace-normal px-0 py-0 text-left font-semibold"
          type="button"
          onClick={() => onOpenDetails(entry)}
        >
          {entry.name}
        </Button>
      </th>
      <td className="whitespace-nowrap px-3 py-2 text-sm">{entry.ecosystem}</td>
      <td className="whitespace-nowrap px-3 py-2 text-sm">{entry.version}</td>
      <td className="max-w-56 break-words px-3 py-2 text-sm">{entry.license}</td>
    </tr>
  );
}

function LicenseTable({
  entries,
  sort,
  onSort,
  onOpenDetails,
}: {
  entries: LicenseEntry[];
  sort: SortState;
  onSort: (field: SortableLicenseField) => void;
  onOpenDetails: (entry: LicenseEntry) => void;
}) {
  const { t } = useTranslation();
  const renderHeader = (field: SortableLicenseField, label: string) => (
    <th scope="col" aria-sort={sort.field === field ? sort.direction : "none"} className="px-3 py-2 font-medium">
      <button
        type="button"
        onClick={() => onSort(field)}
        className="inline-flex min-h-8 items-center gap-1 text-left text-foreground hover:text-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
      >
        {label}
        <span aria-hidden="true" className="text-muted-foreground">
          {sort.field === field ? (sort.direction === "ascending" ? "↑" : "↓") : "↕"}
        </span>
      </button>
    </th>
  );

  return (
    <div className="mt-3 overflow-x-auto rounded-lg border border-border/70">
      <table className="w-full min-w-[38rem] border-collapse text-sm">
        <thead className="bg-muted/50 text-left text-xs text-muted-foreground">
          <tr>
            {renderHeader("name", t("licenses.softwareLabel"))}
            {renderHeader("ecosystem", t("licenses.ecosystemColumnLabel"))}
            {renderHeader("version", t("licenses.versionLabel"))}
            {renderHeader("license", t("licenses.licenseLabel"))}
          </tr>
        </thead>
        <tbody>
          {entries.map((entry) => (
            <LicenseEntryRow
              key={`${entry.ecosystem}:${entry.name}:${entry.version}`}
              entry={entry}
              onOpenDetails={onOpenDetails}
            />
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function LicenseInventoryContent({ inventory }: { inventory: LicenseInventory }) {
  const { t } = useTranslation();
  const [query, setQuery] = useState("");
  const [ecosystem, setEcosystem] = useState("");
  const [sort, setSort] = useState<SortState>({ field: "name", direction: "ascending" });
  const [selectedEntry, setSelectedEntry] = useState<LicenseEntry | null>(null);
  const visibleEntries = useMemo(() => {
    const needle = query.trim().toLocaleLowerCase();
    return inventory.entries.filter((entry) => {
      if (ecosystem && entry.ecosystem !== ecosystem) return false;
      if (!needle) return true;
      const searchable = [
        entry.name,
        entry.version,
        entry.license,
        entry.ecosystem,
        ...entry.origins,
        ...entry.frontend_bundles,
      ]
        .join(" ")
        .toLocaleLowerCase();
      return searchable.includes(needle);
    });
  }, [ecosystem, inventory.entries, query]);
  const sortedEntries = useMemo(() => {
    const direction = sort.direction === "ascending" ? 1 : -1;
    return [...visibleEntries].sort(
      (left, right) =>
        left[sort.field].localeCompare(right[sort.field], undefined, { numeric: true, sensitivity: "base" }) *
        direction,
    );
  }, [sort, visibleEntries]);
  const toggleSort = (field: SortableLicenseField) => {
    setSort((current) =>
      current.field === field
        ? { field, direction: current.direction === "ascending" ? "descending" : "ascending" }
        : { field, direction: "ascending" },
    );
  };
  const ecosystems = [...new Set(inventory.entries.map((entry) => entry.ecosystem))].sort();

  return (
    <>
      <div className="grid min-w-0 gap-3 sm:grid-cols-[minmax(0,1fr)_14rem]">
        <div className="grid gap-1.5">
          <label htmlFor="license-search" className="text-sm font-medium">
            {t("licenses.searchLabel")}
          </label>
          <input
            id="license-search"
            type="search"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder={t("licenses.searchPlaceholder")}
            className="h-10 min-w-0 rounded-md border border-input bg-background px-3 text-sm outline-none focus-visible:ring-2 focus-visible:ring-ring"
          />
        </div>
        <div className="grid gap-1.5">
          <label htmlFor="license-ecosystem" className="text-sm font-medium">
            {t("licenses.ecosystemLabel")}
          </label>
          <select
            id="license-ecosystem"
            value={ecosystem}
            onChange={(event) => setEcosystem(event.target.value)}
            className="h-10 min-w-0 rounded-md border border-input bg-background px-3 text-sm outline-none focus-visible:ring-2 focus-visible:ring-ring"
          >
            <option value="">{t("licenses.allEcosystems")}</option>
            {ecosystems.map((value) => (
              <option key={value} value={value}>
                {value}
              </option>
            ))}
          </select>
        </div>
      </div>
      <p className="mt-4 text-sm text-muted-foreground" aria-live="polite">
        {t("licenses.resultCount", { count: visibleEntries.length })}
      </p>
      {visibleEntries.length === 0 ? (
        <PageState variant="empty" className="min-h-0 rounded-lg border border-border/70 p-4">
          {t("licenses.empty")}
        </PageState>
      ) : (
        <LicenseTable entries={sortedEntries} sort={sort} onSort={toggleSort} onOpenDetails={setSelectedEntry} />
      )}
      <LicenseDetailsModal entry={selectedEntry} inventory={inventory} onClose={() => setSelectedEntry(null)} />
    </>
  );
}

import terminalKit from "terminal-kit";
import type { SharedUsageStats } from "./types.js";

const term = terminalKit.terminal;

export function formatSharedUsageTable(sharedUsage: SharedUsageStats[]): void {
  if (sharedUsage.length === 0) {
    return;
  }

  const isInternalUsage = (feature: string, subfeature: string): boolean => {
    if (subfeature.startsWith(`${feature}:core:`)) {
      return true;
    }
    if (subfeature.startsWith(`${feature}:cross:`)) {
      return false;
    }
    return subfeature.startsWith(`${feature}:`);
  };

  const splitUsage = (feature: string, subfeatures: string[]): { internal: string[]; external: string[] } => {
    const internal: string[] = [];
    const external: string[] = [];
    for (const sub of subfeatures) {
      if (isInternalUsage(feature, sub)) {
        internal.push(sub);
      } else {
        external.push(sub);
      }
    }
    internal.sort();
    external.sort();
    return { internal, external };
  };

  const renderTable = (title: string, rows: SharedUsageStats[]): void => {
    if (rows.length === 0) {
      return;
    }
    term.bold.magenta(`\n${title}\n`);
    const headerRow = [
      "Feature",
      "Export",
      "Kind",
      "Internal Usage Count",
      "Internal Usage List",
      "External Usage Count",
      "External Usage List",
    ];
    const tableData: string[][] = [headerRow];
    for (const entry of rows) {
      const { internal, external } = splitUsage(entry.feature, entry.subfeatures);
      const internalCount = internal.length >= 2 ? `✅(${internal.length})` : `❌(${internal.length})`;
      tableData.push([
        entry.feature,
        entry.symbol,
        entry.kind,
        internalCount,
        internal.join(", "),
        external.length.toString(),
        external.join(", "),
      ]);
    }
    term.table(tableData, {
      hasBorder: true,
      borderChars: "lightRounded",
      borderAttr: { color: "blue" },
      textAttr: { bgColor: "default" },
      firstRowTextAttr: { bgColor: "blue", color: "white", bold: true },
      width: 120,
      fit: true,
    });
  };

  renderTable("Shared Usage (Exports)", sharedUsage);
}

import terminalKit from "terminal-kit";
import { formatSharedUsageTable } from "./formatter-shared-usage.js";
import type {
  DependencyViolation,
  FeatureStatistics,
  LayerStatistics,
  SharedUsageStats,
  SubFeatureStatistics,
} from "./types.js";
import { CROSS_CUTTING_LAYERS, isDependencyLayer, LayerType } from "./types.js";

const term = terminalKit.terminal;

const MATRIX_LAYERS = [
  LayerType.FEATURE,
  LayerType.HOOKS,
  LayerType.COMPONENTS,
  LayerType.UTILS,
  LayerType.TYPES,
  LayerType.PAGES,
  LayerType.CONSTANTS,
  LayerType.LIB,
  LayerType.LOCALES,
  LayerType.EXTERNAL,
];

const ALLOWED_FEATURE_DEPS = new Set([
  LayerType.HOOKS,
  LayerType.COMPONENTS,
  LayerType.UTILS,
  LayerType.TYPES,
  LayerType.CONSTANTS,
  LayerType.LIB,
  LayerType.LOCALES,
  LayerType.TEST,
  LayerType.EXTERNAL,
]);

function formatLayerName(layer: LayerType): string {
  if (layer === LayerType.EXTERNAL) {
    return "3rd Party";
  }
  return layer.charAt(0).toUpperCase() + layer.slice(1);
}

function createFeatureTableHeader(): string[] {
  const headerRow = ["Feature", "Status", "Files", "LOC", "Violations"];
  for (const layer of MATRIX_LAYERS) {
    headerRow.push(formatLayerName(layer));
  }
  return headerRow;
}

function formatDependencyCell(layer: LayerType, depCount: number): string {
  const isAllowed = layer === LayerType.FEATURE || ALLOWED_FEATURE_DEPS.has(layer);

  if (isAllowed) {
    return depCount > 0 ? `✅(${depCount})` : "✅";
  }
  return depCount > 0 ? `❌(${depCount})` : "🚫";
}

function createFeatureTableRow(stats: FeatureStatistics): string[] {
  const statusIcon = stats.violations === 0 ? "✅" : "❌";

  const row = [
    stats.name,
    statusIcon,
    stats.files.toString(),
    stats.linesOfCode.toString(),
    stats.violations.toString(),
  ];

  for (const layer of MATRIX_LAYERS) {
    const depCount = isDependencyLayer(layer) ? stats.dependencies[layer] : 0;
    row.push(formatDependencyCell(layer, depCount));
  }

  return row;
}

function formatFeatureStatisticsTable(featureStats: Map<string, FeatureStatistics>): void {
  if (featureStats.size === 0) {
    return;
  }

  term.bold.magenta("\nFeature Statistics\n");

  const headerRow = createFeatureTableHeader();
  const featureTableData: string[][] = [headerRow];
  const sortedFeatures = Array.from(featureStats.values()).sort((a, b) => a.name.localeCompare(b.name));

  for (const stats of sortedFeatures) {
    featureTableData.push(createFeatureTableRow(stats));
  }

  term.table(featureTableData, {
    hasBorder: true,
    borderChars: "lightRounded",
    borderAttr: { color: "blue" },
    textAttr: { bgColor: "default" },
    firstRowTextAttr: { bgColor: "blue", color: "white", bold: true },
    width: 120,
    fit: true,
  });
}

function formatSubFeatureStatisticsTable(subFeatureStats: Map<string, SubFeatureStatistics>): void {
  if (subFeatureStats.size === 0) {
    return;
  }

  term.bold.magenta("\nSubfeature Statistics\n");

  const headerRow = ["Feature", "Subfeature", "Status", "Files", "LOC", "Violations"];
  for (const layer of MATRIX_LAYERS) {
    headerRow.push(formatLayerName(layer));
  }

  const subFeatureTableData: string[][] = [headerRow];
  const sortedSubFeatures = Array.from(subFeatureStats.values()).sort((a, b) => {
    const featureCompare = a.feature.localeCompare(b.feature);
    if (featureCompare !== 0) {
      return featureCompare;
    }
    return a.name.localeCompare(b.name);
  });

  for (const stats of sortedSubFeatures) {
    const statusIcon = stats.violations === 0 ? "✅" : "❌";
    const row = [
      stats.feature,
      stats.name,
      statusIcon,
      stats.files.toString(),
      stats.linesOfCode.toString(),
      stats.violations.toString(),
    ];

    for (const layer of MATRIX_LAYERS) {
      const depCount = isDependencyLayer(layer) ? stats.dependencies[layer] : 0;
      row.push(formatDependencyCell(layer, depCount));
    }

    subFeatureTableData.push(row);
  }

  term.table(subFeatureTableData, {
    hasBorder: true,
    borderChars: "lightRounded",
    borderAttr: { color: "blue" },
    textAttr: { bgColor: "default" },
    firstRowTextAttr: { bgColor: "blue", color: "white", bold: true },
    width: 120,
    fit: true,
  });
}
function formatLayerStatisticsTable(layerStats: Map<LayerType, LayerStatistics>): void {
  term.bold.magenta("\nCross-Cutting Layer Statistics\n");

  const layerHeaderRow = ["Layer", "Status", "Files", "LOC", "Violations"];
  for (const layer of MATRIX_LAYERS) {
    layerHeaderRow.push(formatLayerName(layer));
  }

  const layerTableData: string[][] = [layerHeaderRow];

  for (const layer of CROSS_CUTTING_LAYERS) {
    const stats = layerStats.get(layer);
    if (!stats || stats.files === 0) {
      continue;
    }

    const statusIcon = stats.violations === 0 ? "✅" : "❌";

    const row = [layer, statusIcon, stats.files.toString(), stats.linesOfCode.toString(), stats.violations.toString()];

    for (const depLayer of MATRIX_LAYERS) {
      const depCount = isDependencyLayer(depLayer) ? stats.dependencies[depLayer] : 0;
      row.push(depCount > 0 ? `✅(${depCount})` : "✅");
    }

    layerTableData.push(row);
  }

  term.table(layerTableData, {
    hasBorder: true,
    borderChars: "lightRounded",
    borderAttr: { color: "blue" },
    textAttr: { bgColor: "default" },
    firstRowTextAttr: { bgColor: "blue", color: "white", bold: true },
    width: 120,
    fit: true,
  });

  term("\n");
}

function formatViolationsTable(violations: DependencyViolation[]): void {
  const filteredViolations = violations.filter((violation) => violation.filePath !== "__shared_usage__");
  if (violations.length === 0) {
    term.green("✅ No Feature-Based Architecture dependency violations found.\n");
    term.yellow("⚠️  Note: This tool only checks import dependencies. Implementation-level violations may exist.\n");
    return;
  }
  if (filteredViolations.length === 0) {
    term.red("❌ Feature-Based Architecture dependency violations found.\n");
    term.yellow("ℹ️  Shared Usage violations are reported in the Shared Usage table.\n");
    return;
  }

  const violationsByFile = new Map<string, DependencyViolation[]>();
  for (const violation of filteredViolations) {
    if (!violationsByFile.has(violation.filePath)) {
      violationsByFile.set(violation.filePath, []);
    }
    violationsByFile.get(violation.filePath)!.push(violation);
  }

  term.red("❌ Feature-Based Architecture dependency violations found:\n\n");

  for (const [filePath, fileViolations] of violationsByFile) {
    if (filePath !== "__shared_usage__") {
      term.bold.cyan(`📁 ${filePath}\n`);
    }

    const violationTableData: string[][] = [["Line", "Import Statement", "Violation Type"]];

    for (const violation of fileViolations) {
      violationTableData.push([
        violation.line.toString(),
        violation.importStatement,
        `${violation.violationType} (not allowed)`,
      ]);
    }

    term.table(violationTableData, {
      hasBorder: true,
      borderChars: "lightRounded",
      borderAttr: { color: "red" },
      textAttr: { bgColor: "default" },
      firstRowTextAttr: { bgColor: "red", color: "white", bold: true },
      width: 120,
      fit: true,
    });

    term("\n");
  }

  const totalFiles = violationsByFile.size;
  const totalViolations = filteredViolations.length;

  term.bold(`📊 Summary: Found ${totalFiles} files with ${totalViolations} violations.\n`);
}

export function formatViolations(
  violations: DependencyViolation[],
  featureStats: Map<string, FeatureStatistics>,
  subFeatureStats: Map<string, SubFeatureStatistics>,
  sharedUsageStats: SharedUsageStats[],
  layerStats: Map<LayerType, LayerStatistics>,
): void {
  formatFeatureStatisticsTable(featureStats);
  formatSubFeatureStatisticsTable(subFeatureStats);
  formatSharedUsageTable(sharedUsageStats);
  formatLayerStatisticsTable(layerStats);
  formatViolationsTable(violations);
}

const REACT_COMPONENTS_TRACK = "Components ⚛";
const REACT_COMPONENT_NAME_PREFIX = "\u200b";

const isReactPerformanceMeasure = (entry: PerformanceEntry): boolean => {
  if (entry.name.startsWith(REACT_COMPONENT_NAME_PREFIX)) {
    return true;
  }

  const detail = Reflect.get(entry, "detail");
  if (typeof detail !== "object" || detail === null) {
    return false;
  }

  const devtools = Reflect.get(detail, "devtools");
  return typeof devtools === "object" && devtools !== null && Reflect.get(devtools, "track") === REACT_COMPONENTS_TRACK;
};

export const clearReactPerformanceMeasures = (): void => {
  const browserPerformance = globalThis.performance;
  if (typeof browserPerformance === "undefined" || typeof browserPerformance.getEntriesByType !== "function") {
    return;
  }

  for (const entry of browserPerformance.getEntriesByType("measure")) {
    if (isReactPerformanceMeasure(entry)) {
      browserPerformance.clearMeasures(entry.name);
    }
  }
};

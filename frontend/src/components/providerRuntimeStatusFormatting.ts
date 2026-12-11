const BYTE_SIZE_BASE = 1024;
const BYTE_SIZE_UNITS = ["B", "KiB", "MiB", "GiB"] as const;

export const formatNumber = (value: number): string => Number.parseFloat(value.toFixed(1)).toString();

export const formatPercent = (value: number): string => `${formatNumber(value)}%`;

export const formatRatioPercent = (used: number, total: number): string =>
  total <= 0 ? "-" : formatPercent((used / total) * 100);

export const formatBytesLike = (bytes: number, referenceBytes: number): string => {
  if (bytes === 0) return `0 ${getByteUnit(referenceBytes)}`;
  const unitIndex = getByteUnitIndex(referenceBytes);
  return `${Number.parseFloat((bytes / BYTE_SIZE_BASE ** unitIndex).toFixed(1))} ${BYTE_SIZE_UNITS[unitIndex]}`;
};

export const formatDateTime = (value: string): string => {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return new Intl.DateTimeFormat(undefined, {
    dateStyle: "medium",
    timeStyle: "medium",
  }).format(date);
};

type RelativeTimeUnit = "second" | "minute" | "hour" | "day" | "month" | "year";

type RelativeTime = {
  value: number;
  unit: RelativeTimeUnit;
};

const SECOND_MS = 1_000;
const MINUTE_MS = 60 * SECOND_MS;
const HOUR_MS = 60 * MINUTE_MS;
const DAY_MS = 24 * HOUR_MS;
const MONTH_MS = 30 * DAY_MS;
const YEAR_MS = 12 * MONTH_MS;

const getRelativeTime = (targetMs: number, nowMs: number): RelativeTime => {
  const diffMs = targetMs - nowMs;
  const absoluteDiffMs = Math.abs(diffMs);
  const unitAndMilliseconds: readonly [RelativeTimeUnit, number][] = [
    ["year", YEAR_MS],
    ["month", MONTH_MS],
    ["day", DAY_MS],
    ["hour", HOUR_MS],
    ["minute", MINUTE_MS],
    ["second", SECOND_MS],
  ];
  const [unit, milliseconds] = unitAndMilliseconds.find(([, unitMs]) => absoluteDiffMs >= unitMs) ?? [
    "second",
    SECOND_MS,
  ];
  const amount = Math.floor(absoluteDiffMs / milliseconds);

  return { unit, value: diffMs > 0 ? amount : -amount };
};

export const formatRelativeTime = (value: string, nowMs: number, locale: string): string => {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "-";

  const relativeTime = getRelativeTime(date.getTime(), nowMs);
  return new Intl.RelativeTimeFormat(locale, { numeric: "always" }).format(relativeTime.value, relativeTime.unit);
};

export const formatOptionalPercent = (value: number | null | undefined): string =>
  value === null || value === undefined ? "-" : formatPercent(value);

export const formatOptionalTemperature = (value: number | null | undefined): string =>
  value === null || value === undefined ? "-" : `${value} C`;

const getByteUnit = (bytes: number): string => BYTE_SIZE_UNITS[getByteUnitIndex(bytes)];

const getByteUnitIndex = (bytes: number): number => {
  if (bytes <= 0) return 0;
  return Math.min(Math.floor(Math.log(bytes) / Math.log(BYTE_SIZE_BASE)), BYTE_SIZE_UNITS.length - 1);
};

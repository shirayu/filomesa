const BYTE_SIZE_BASE = 1024;
const BYTE_SIZE_UNITS = ["B", "KiB", "MiB", "GiB"];

/** Sole sanctioned ByteSize -> human-readable conversion. Base-1024 (KiB/MiB), per ByteSize's contract. */
export function formatBytes(bytes: number): string {
  if (bytes === 0) return "0 B";
  const i = Math.floor(Math.log(bytes) / Math.log(BYTE_SIZE_BASE));
  return `${Number.parseFloat((bytes / BYTE_SIZE_BASE ** i).toFixed(1))} ${BYTE_SIZE_UNITS[i]}`;
}

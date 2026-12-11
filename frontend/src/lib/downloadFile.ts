/**
 * Triggers a browser download by clicking a transient <a> element.
 * Centralized so tests only need to mock this module instead of
 * reimplementing anchor-click plumbing (and forgetting to stub it).
 */
const triggerAnchorDownload = <TFilename extends string>(href: string, filename?: TFilename): void => {
  const anchor = document.createElement("a");
  anchor.href = href;
  if (filename !== undefined) {
    anchor.download = filename;
  }
  anchor.click();
};

/** Downloads a URL (e.g. a server-provided link) without creating a blob. */
export const downloadUrl = <TFilename extends string>(url: string, filename?: TFilename): void => {
  triggerAnchorDownload(url, filename);
};

/** Serializes content into a Blob, downloads it, and revokes the object URL. */
export const downloadBlob = <TFilename extends string>(
  content: BlobPart,
  filename: TFilename,
  mimeType: string,
): void => {
  const blob = new Blob([content], { type: mimeType });
  const url = URL.createObjectURL(blob);
  try {
    triggerAnchorDownload(url, filename);
  } finally {
    URL.revokeObjectURL(url);
  }
};

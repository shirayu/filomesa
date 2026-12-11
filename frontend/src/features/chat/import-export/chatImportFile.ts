const ZIP_MIME_TYPES = new Set(["application/zip", "application/x-zip-compressed"]);

export const isZipImportFile = (file: File): boolean =>
  file.name.toLowerCase().endsWith(".zip") || ZIP_MIME_TYPES.has(file.type.toLowerCase());

const LOCAL_FILE_HEADER_SIGNATURE = 0x04034b50;
const CENTRAL_DIRECTORY_HEADER_SIGNATURE = 0x02014b50;
const END_OF_CENTRAL_DIRECTORY_SIGNATURE = 0x06054b50;

const crc32 = (data: Uint8Array): number => {
  let checksum = 0xffffffff;
  for (const byte of data) {
    checksum ^= byte;
    for (let bit = 0; bit < 8; bit += 1) {
      checksum = (checksum >>> 1) ^ (checksum & 1 ? 0xedb88320 : 0);
    }
  }
  return (checksum ^ 0xffffffff) >>> 0;
};

const writeUint16 = (view: DataView, offset: number, value: number): void => {
  view.setUint16(offset, value, true);
};

const writeUint32 = (view: DataView, offset: number, value: number): void => {
  view.setUint32(offset, value, true);
};

/** Build a minimal ZIP archive containing one UTF-8 file without compression. */
export const buildChatExportZip = (filename: string, content: string): Blob => {
  const encoder = new TextEncoder();
  const filenameBytes = encoder.encode(filename);
  const contentBytes = encoder.encode(content);
  const checksum = crc32(contentBytes);
  const localHeaderSize = 30;
  const centralHeaderSize = 46;
  const endRecordSize = 22;
  const centralDirectoryOffset = localHeaderSize + filenameBytes.length + contentBytes.length;
  const totalSize = centralDirectoryOffset + centralHeaderSize + filenameBytes.length + endRecordSize;
  const archive = new Uint8Array(totalSize);
  const view = new DataView(archive.buffer);

  writeUint32(view, 0, LOCAL_FILE_HEADER_SIGNATURE);
  writeUint16(view, 4, 20);
  writeUint16(view, 6, 0);
  writeUint16(view, 8, 0);
  writeUint16(view, 10, 0);
  writeUint16(view, 12, 0);
  writeUint32(view, 14, checksum);
  writeUint32(view, 18, contentBytes.length);
  writeUint32(view, 22, contentBytes.length);
  writeUint16(view, 26, filenameBytes.length);
  writeUint16(view, 28, 0);
  archive.set(filenameBytes, localHeaderSize);
  archive.set(contentBytes, localHeaderSize + filenameBytes.length);

  const centralHeader = centralDirectoryOffset;
  writeUint32(view, centralHeader, CENTRAL_DIRECTORY_HEADER_SIGNATURE);
  writeUint16(view, centralHeader + 4, 20);
  writeUint16(view, centralHeader + 6, 20);
  writeUint16(view, centralHeader + 8, 0);
  writeUint16(view, centralHeader + 10, 0);
  writeUint16(view, centralHeader + 12, 0);
  writeUint16(view, centralHeader + 14, 0);
  writeUint32(view, centralHeader + 16, checksum);
  writeUint32(view, centralHeader + 20, contentBytes.length);
  writeUint32(view, centralHeader + 24, contentBytes.length);
  writeUint16(view, centralHeader + 28, filenameBytes.length);
  writeUint16(view, centralHeader + 30, 0);
  writeUint16(view, centralHeader + 32, 0);
  writeUint16(view, centralHeader + 34, 0);
  writeUint16(view, centralHeader + 36, 0);
  writeUint32(view, centralHeader + 38, 0);
  writeUint32(view, centralHeader + 42, 0);
  archive.set(filenameBytes, centralHeader + centralHeaderSize);

  const endRecord = centralHeader + centralHeaderSize + filenameBytes.length;
  writeUint32(view, endRecord, END_OF_CENTRAL_DIRECTORY_SIGNATURE);
  writeUint16(view, endRecord + 4, 0);
  writeUint16(view, endRecord + 6, 0);
  writeUint16(view, endRecord + 8, 1);
  writeUint16(view, endRecord + 10, 1);
  writeUint32(view, endRecord + 12, centralHeaderSize + filenameBytes.length);
  writeUint32(view, endRecord + 16, centralDirectoryOffset);
  writeUint16(view, endRecord + 20, 0);

  return new Blob([archive], { type: "application/zip" });
};

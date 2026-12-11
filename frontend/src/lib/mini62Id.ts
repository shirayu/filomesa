import { validate as isUuid, version as uuidVersion } from "uuid";

const BASE62_ALPHABET = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz";
const BASE62_SET = new Set(BASE62_ALPHABET.split(""));

const isLowercaseAlphanumeric = (char: string): boolean => (char >= "a" && char <= "z") || (char >= "0" && char <= "9");

const assertPrefix = (prefix: string): void => {
  if (prefix.length === 0 || ![...prefix].every(isLowercaseAlphanumeric)) {
    throw new Error("Mini62ID prefix must be lowercase alphanumeric");
  }
};

const isUuidV4 = (value: string): boolean => {
  return isUuid(value) && uuidVersion(value) === 4;
};

const normalizeUuid = (uuid: string): string => {
  if (!isUuidV4(uuid)) {
    throw new Error("id must be a UUID v4");
  }
  return uuid.toLowerCase();
};

const uuidToHex = (uuid: string): string => uuid.replaceAll("-", "").toLowerCase();

const hexToUuid = (hex: string): string => {
  return `${hex.slice(0, 8)}-${hex.slice(8, 12)}-${hex.slice(12, 16)}-${hex.slice(16, 20)}-${hex.slice(20, 32)}`;
};

const encodeBase62 = (value: bigint): string => {
  if (value === 0n) {
    return "0";
  }

  let current = value;
  let encoded = "";
  while (current > 0n) {
    const remainder = Number(current % 62n);
    encoded = BASE62_ALPHABET[remainder] + encoded;
    current /= 62n;
  }
  return encoded;
};

const decodeBase62 = (value: string): bigint => {
  if (!value?.split("").every((char) => BASE62_SET.has(char))) {
    throw new Error("Mini62ID payload must be Base62");
  }

  let result = 0n;
  for (const char of value) {
    const index = BASE62_ALPHABET.indexOf(char);
    result = result * 62n + BigInt(index);
  }
  return result;
};

export const isMini62Id = (prefix: string, value: string): boolean => {
  assertPrefix(prefix);
  const expectedPrefix = `${prefix}_`;
  if (!value.startsWith(expectedPrefix)) {
    return false;
  }
  const payload = value.slice(expectedPrefix.length);
  if (!payload?.split("").every((char) => BASE62_SET.has(char))) {
    return false;
  }

  try {
    const decoded = decodeMini62IdToUuid(prefix, value);
    return isUuidV4(decoded);
  } catch {
    return false;
  }
};

export const encodeUuidToMini62Id = (prefix: string, uuid: string): string => {
  assertPrefix(prefix);
  const normalized = normalizeUuid(uuid);
  const value = BigInt(`0x${uuidToHex(normalized)}`);
  return `${prefix}_${encodeBase62(value)}`;
};

export const decodeMini62IdToUuid = (prefix: string, value: string): string => {
  assertPrefix(prefix);

  if (isUuidV4(value)) {
    return value.toLowerCase();
  }

  const expectedPrefix = `${prefix}_`;
  if (!value.startsWith(expectedPrefix)) {
    throw new Error(`Mini62ID must start with '${expectedPrefix}'`);
  }

  const payload = value.slice(expectedPrefix.length);
  const decoded = decodeBase62(payload);
  const hex = decoded.toString(16).padStart(32, "0");
  if (hex.length > 32) {
    throw new Error("Mini62ID payload is out of UUID range");
  }

  const uuid = hexToUuid(hex);
  return normalizeUuid(uuid);
};

/**
 * Type-safe browser storage wrappers with JSON serialization.
 * Provides unified storage management across the application.
 */

import type { StorageArea, StorageKey, StorageKeyMetadata } from "@/constants/cache";
import { STORAGE_KEY_METADATA, STORAGE_KEYS } from "@/constants/cache";

interface BaseStorageConfig {
  key: StorageKey;
}

export interface StorageConfig<T> extends BaseStorageConfig {
  defaultValue?: T;
  serializer?: (value: T) => string;
  deserializer: (value: string) => T;
}

interface UnparsedStorageConfig extends BaseStorageConfig {
  defaultValue?: unknown;
  serializer?: (value: unknown) => string;
  deserializer?: (value: string) => unknown;
}

type StorageWriteConfig<T> = BaseStorageConfig & {
  serializer?: (value: T) => string;
};

const readStorageValue = (storage: Storage, config: UnparsedStorageConfig, area: StorageArea): unknown | null => {
  try {
    const item = storage.getItem(config.key);
    if (item === null) {
      return config.defaultValue ?? null;
    }

    if (config.deserializer) {
      return config.deserializer(item);
    }

    return JSON.parse(item);
  } catch (error) {
    console.error(`Error reading from ${area}Storage (key: ${config.key}):`, error);
    return config.defaultValue ?? null;
  }
};

const writeStorageValue = <T>(
  storage: Storage,
  config: StorageWriteConfig<T>,
  value: T,
  area: StorageArea,
): boolean => {
  try {
    const serialized = config.serializer ? config.serializer(value) : JSON.stringify(value);
    storage.setItem(config.key, serialized);
    return true;
  } catch (error) {
    console.error(`Error writing to ${area}Storage (key: ${config.key}):`, error);
    return false;
  }
};

const removeStorageKey = (storage: Storage, key: StorageKey, area: StorageArea): void => {
  try {
    storage.removeItem(key);
  } catch (error) {
    console.error(`Error removing from ${area}Storage (key: ${key}):`, error);
  }
};

export const parseStoredBoolean = (value: string): boolean => {
  const parsed = JSON.parse(value);
  if (typeof parsed !== "boolean") throw new Error("Expected stored boolean");
  return parsed;
};

/**
 * Get value from localStorage with type safety
 */
export function getStorageValue<T>(config: StorageConfig<T>): T | null;
export function getStorageValue(config: UnparsedStorageConfig): unknown | null;
export function getStorageValue(config: UnparsedStorageConfig): unknown | null {
  return readStorageValue(localStorage, config, "local");
}

/**
 * Set value to localStorage with type safety
 */
export function setStorageValue<T>(config: StorageWriteConfig<T>, value: T): boolean {
  return writeStorageValue(localStorage, config, value, "local");
}

/**
 * Remove value from localStorage
 */
export function removeStorageValue(key: StorageKey): void {
  removeStorageKey(localStorage, key, "local");
}

/** Remove the retired workflow pin preference through the shared storage boundary. */
export function removeLegacyWorkflowPinnedPreference(): void {
  try {
    localStorage.removeItem("workflow_pinned");
  } catch (error) {
    console.error("Error removing retired workflow pin preference from localStorage:", error);
  }
}

export function getSessionStorageValue<T>(config: StorageConfig<T>): T | null;
export function getSessionStorageValue(config: UnparsedStorageConfig): unknown | null;
export function getSessionStorageValue(config: UnparsedStorageConfig): unknown | null {
  return readStorageValue(sessionStorage, config, "session");
}

export function setSessionStorageValue<T>(config: StorageWriteConfig<T>, value: T): boolean {
  return writeStorageValue(sessionStorage, config, value, "session");
}

export function removeSessionStorageValue(key: StorageKey): void {
  removeStorageKey(sessionStorage, key, "session");
}

/**
 * Clear all localStorage items
 */
export function clearStorage(): void {
  try {
    localStorage.clear();
  } catch (error) {
    console.error("Error clearing localStorage:", error);
  }
}

/**
 * Clear user-scoped localStorage items without removing application/device-scoped state.
 */
export function clearUserScopedStorage(): void {
  for (const key of Object.values(STORAGE_KEYS)) {
    const metadata: StorageKeyMetadata = STORAGE_KEY_METADATA[key];
    if (metadata.logoutBehavior === "clear") {
      if (metadata.area === "session") {
        removeSessionStorageValue(key);
      } else {
        removeStorageValue(key);
      }
    }
  }
}

/** Check if a key exists in localStorage. */
export function hasStorageKey(key: StorageKey): boolean {
  return localStorage.getItem(key) !== null;
}

/** Check if a key exists in sessionStorage. */
export function hasSessionStorageKey(key: StorageKey): boolean {
  return sessionStorage.getItem(key) !== null;
}

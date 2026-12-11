import { useCallback, useEffect, useState } from "react";
import { STORAGE_KEY_METADATA } from "@/constants/cache";
import type { StorageConfig } from "@/services/storage";
import { getStorageValue, removeStorageValue, setStorageValue } from "@/services/storage";

/**
 * React hook for type-safe localStorage access with automatic synchronization
 * @param config Storage configuration with key and optional default value
 * @returns [storedValue, setValue, removeValue]
 */
export function useLocalStorage<T>(config: StorageConfig<T>): [T | null, (value: T) => void, () => void] {
  const { key, defaultValue, serializer, deserializer } = config;
  const [storedValue, setStoredValue] = useState<T | null>(() => {
    return getStorageValue(config);
  });
  const readSerializedValue = useCallback(
    (serializedValue: string | null): T | null => {
      if (serializedValue === null) return defaultValue ?? null;
      try {
        return deserializer(serializedValue);
      } catch (error) {
        console.error(`Error reading from localStorage (key: ${key}):`, error);
        return defaultValue ?? null;
      }
    },
    [defaultValue, deserializer, key],
  );
  const setValue = useCallback(
    (value: T) => {
      setStoredValue(value);
      setStorageValue({ key, serializer }, value);

      // Notify other tabs/windows
      window.dispatchEvent(
        new CustomEvent("storage-change", {
          detail: { key, value },
        }),
      );
    },
    [key, serializer],
  );

  const removeValue = useCallback(() => {
    setStoredValue(defaultValue ?? null);
    removeStorageValue(key);

    // Notify other tabs/windows
    window.dispatchEvent(
      new CustomEvent("storage-change", {
        detail: { key, value: null },
      }),
    );
  }, [defaultValue, key]);

  // Listen for storage changes from other tabs/windows
  useEffect(() => {
    const handleStorageChange = (e: Event) => {
      if (!(e instanceof CustomEvent) || e.detail === null || typeof e.detail !== "object" || !("key" in e.detail)) {
        return;
      }
      if (e.detail.key === key) {
        setStoredValue(getStorageValue({ key, defaultValue, serializer, deserializer }));
      }
    };

    const handleNativeStorageChange = (e: StorageEvent) => {
      if (STORAGE_KEY_METADATA[key].tabSyncBehavior !== "notify") {
        return;
      }
      if (e.key === key) {
        setStoredValue(readSerializedValue(e.newValue));
      }
    };

    window.addEventListener("storage-change", handleStorageChange);
    window.addEventListener("storage", handleNativeStorageChange);

    return () => {
      window.removeEventListener("storage-change", handleStorageChange);
      window.removeEventListener("storage", handleNativeStorageChange);
    };
  }, [defaultValue, deserializer, key, readSerializedValue, serializer]);

  return [storedValue, setValue, removeValue];
}

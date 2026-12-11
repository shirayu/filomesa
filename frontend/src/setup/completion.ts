import { STORAGE_KEYS } from "@/constants/cache";
import {
  getSessionStorageValue,
  hasSessionStorageKey,
  parseStoredBoolean,
  removeSessionStorageValue,
  setSessionStorageValue,
} from "@/services/storage";

export const readSetupCompleted = (): boolean => {
  const value = getSessionStorageValue({
    key: STORAGE_KEYS.SETUP_COMPLETED,
    deserializer: parseStoredBoolean,
  });
  if (value !== null) return value;
  if (hasSessionStorageKey(STORAGE_KEYS.SETUP_COMPLETED)) {
    removeSessionStorageValue(STORAGE_KEYS.SETUP_COMPLETED);
  }
  return false;
};

export const markSetupCompleted = (): boolean => setSessionStorageValue({ key: STORAGE_KEYS.SETUP_COMPLETED }, true);

export const clearSetupCompleted = (): void => {
  removeSessionStorageValue(STORAGE_KEYS.SETUP_COMPLETED);
};

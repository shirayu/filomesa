import { CHAT_ERROR_CODE } from "@/types/api/contracts.gen";
import { normalizeApiError } from "./apiError";

export const isSessionGoneError = (error: unknown): boolean => {
  const normalized = normalizeApiError(error);
  return normalized.status === 404 || normalized.code === CHAT_ERROR_CODE.SESSION_NOT_FOUND;
};

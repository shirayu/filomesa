import { STORAGE_KEYS } from "@/constants/cache";
import {
  getSessionStorageValue,
  hasSessionStorageKey,
  removeSessionStorageValue,
  setSessionStorageValue,
} from "@/services/storage";
import { type ChatBoundaryKey, parseChatBoundaryKey, parseUserId, type UserId } from "@/types/semantic-types.gen";

const COMPOSER_TEXT_DRAFT_VERSION = 1;

export interface ComposerTextDraftRecord {
  version: typeof COMPOSER_TEXT_DRAFT_VERSION;
  userId: UserId;
  chatBoundaryKey: ChatBoundaryKey;
  text: string;
}

const isRecord = (value: unknown): value is Record<string, unknown> => typeof value === "object" && value !== null;

const parseComposerTextDraft = (serialized: string): ComposerTextDraftRecord => {
  const parsed: unknown = JSON.parse(serialized);
  if (
    !isRecord(parsed) ||
    parsed.version !== COMPOSER_TEXT_DRAFT_VERSION ||
    typeof parsed.user_id !== "string" ||
    typeof parsed.chat_boundary_key !== "string" ||
    typeof parsed.text !== "string"
  ) {
    throw new Error("Invalid composer text draft record");
  }

  return {
    version: COMPOSER_TEXT_DRAFT_VERSION,
    userId: parseUserId(parsed.user_id),
    chatBoundaryKey: parseChatBoundaryKey(parsed.chat_boundary_key),
    text: parsed.text,
  };
};

export const readComposerTextDraft = (): ComposerTextDraftRecord | null => {
  const record = getSessionStorageValue({
    key: STORAGE_KEYS.COMPOSER_TEXT_DRAFT,
    deserializer: parseComposerTextDraft,
  });
  if (record !== null || !hasSessionStorageKey(STORAGE_KEYS.COMPOSER_TEXT_DRAFT)) return record;

  removeSessionStorageValue(STORAGE_KEYS.COMPOSER_TEXT_DRAFT);
  return null;
};

export const writeComposerTextDraft = (record: Omit<ComposerTextDraftRecord, "version">): boolean =>
  setSessionStorageValue(
    { key: STORAGE_KEYS.COMPOSER_TEXT_DRAFT },
    {
      version: COMPOSER_TEXT_DRAFT_VERSION,
      user_id: record.userId,
      chat_boundary_key: record.chatBoundaryKey,
      text: record.text,
    },
  );

export const clearComposerTextDraft = (): void => {
  removeSessionStorageValue(STORAGE_KEYS.COMPOSER_TEXT_DRAFT);
};

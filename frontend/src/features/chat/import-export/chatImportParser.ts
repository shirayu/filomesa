import { CHAT_ERROR_CODE } from "@/types/api/contracts.gen";
import { zExportFormatVersion } from "@/types/api/zod.gen";
import { formatZodIssuesForSafeDetail } from "@/types/errors";
import { parseByteSize, parseSessionRevision, type SessionRevision } from "@/types/semantic-types.gen";
import { formatBytes } from "@/utils/formatBytes";
import { ChatImportError } from "./chatImportError";
import { normalizeImportedMessage, validateUniqueImportedMessageIds } from "./chatImportMessages";
import { type ImportedChatPortableDocument, zImportedChatPortableDocument } from "./chatImportSchema";

export { ChatImportError } from "./chatImportError";
export { materializeTempImportMessages } from "./chatImportMessages";
export type { ImportedChatPortableDocument } from "./chatImportSchema";

const MAX_FILE_SIZE = parseByteSize(10 * 1024 * 1024); // 10 MiB
const SUPPORTED_FORMAT_VERSIONS = zExportFormatVersion.options;

const isRecord = (value: unknown): value is Record<string, unknown> =>
  value !== null && typeof value === "object" && !Array.isArray(value);

const normalizeSessionRevision = (value: unknown): SessionRevision => {
  if (value === undefined) return parseSessionRevision(1);
  if (typeof value !== "number") {
    throw new ChatImportError("Invalid 'session.revision' field", CHAT_ERROR_CODE.IMPORT_INVALID_FORMAT);
  }

  try {
    return parseSessionRevision(value);
  } catch {
    throw new ChatImportError("Invalid 'session.revision' field", CHAT_ERROR_CODE.IMPORT_INVALID_FORMAT);
  }
};

/**
 * Parse and validate a chat import file (JSON or TOML format)
 */
export const parseChatImportFile = async (file: File): Promise<ImportedChatPortableDocument> => {
  // Check file size
  if (file.size > MAX_FILE_SIZE) {
    throw new ChatImportError(
      `File size exceeds maximum allowed size (${formatBytes(MAX_FILE_SIZE)})`,
      CHAT_ERROR_CODE.IMPORT_FILE_TOO_LARGE,
    );
  }

  const fileContent = await file.text();
  const fileExtension = file.name.split(".").pop()?.toLowerCase();

  let data: unknown;

  try {
    if (fileExtension === "json") {
      data = JSON.parse(fileContent);
    } else if (fileExtension === "toml") {
      const { default: TOML } = await import("smol-toml");
      data = TOML.parse(fileContent);
    } else {
      throw new ChatImportError(
        "Unsupported file format. Please use JSON or TOML files.",
        CHAT_ERROR_CODE.IMPORT_INVALID_FORMAT,
      );
    }
  } catch (error) {
    if (error instanceof ChatImportError) {
      throw error;
    }
    throw new ChatImportError(
      `Failed to parse ${fileExtension?.toUpperCase()} file: ${String(error)}`,
      CHAT_ERROR_CODE.IMPORT_PARSE_ERROR,
    );
  }

  // Validate the structure
  return validateChatHistoryResponse(data);
};

/**
 * Validate that the parsed data matches the portable document schema.
 */
const validateChatHistoryResponse = (data: unknown): ImportedChatPortableDocument => {
  if (!data || typeof data !== "object") {
    throw new ChatImportError("Invalid data structure: expected an object", CHAT_ERROR_CODE.IMPORT_INVALID_FORMAT);
  }

  if (!isRecord(data)) {
    throw new ChatImportError("Invalid data structure: expected an object", CHAT_ERROR_CODE.IMPORT_INVALID_FORMAT);
  }
  const record = data;

  validateExportInfo(record);
  validateSession(record);
  const messages = validateMessages(record);
  validateWorkflowExecutionHistory(record);

  const session = record.session;
  if (!isRecord(session)) {
    throw new ChatImportError("Missing or invalid 'session' field", CHAT_ERROR_CODE.IMPORT_INVALID_FORMAT);
  }

  // Normalize all messages to v4 shape (parts only)
  const normalized = {
    ...record,
    session: { ...session, revision: normalizeSessionRevision(session.revision) },
    messages: messages.map(normalizeImportedMessage),
  };

  const parsed = zImportedChatPortableDocument.safeParse(normalized);
  if (!parsed.success) {
    throw new ChatImportError(
      `Invalid portable chat document:\n${formatZodIssuesForSafeDetail(parsed.error.issues)}`,
      CHAT_ERROR_CODE.IMPORT_INVALID_FORMAT,
    );
  }
  validateUniqueImportedMessageIds(parsed.data.messages);
  return parsed.data;
};

/**
 * workflow_execution_history is optional (see ChatPortableImportDocument): the import
 * save path never reads it back, so a missing field falls through to the schema's
 * empty-history fallback. When present, still reject a malformed shape.
 */
const validateWorkflowExecutionHistory = (record: Record<string, unknown>): void => {
  if (record.workflow_execution_history === undefined || record.workflow_execution_history === null) {
    return;
  }

  if (!isRecord(record.workflow_execution_history)) {
    throw new ChatImportError("Invalid 'workflow_execution_history' field", CHAT_ERROR_CODE.IMPORT_INVALID_FORMAT);
  }

  const workflowExecutionHistory = record.workflow_execution_history;
  if (!Array.isArray(workflowExecutionHistory.entries)) {
    throw new ChatImportError(
      "Missing or invalid 'workflow_execution_history.entries' field",
      CHAT_ERROR_CODE.IMPORT_INVALID_FORMAT,
    );
  }

  if (
    workflowExecutionHistory.next_cursor !== undefined &&
    workflowExecutionHistory.next_cursor !== null &&
    typeof workflowExecutionHistory.next_cursor !== "string"
  ) {
    throw new ChatImportError(
      "Invalid 'workflow_execution_history.next_cursor' field",
      CHAT_ERROR_CODE.IMPORT_INVALID_FORMAT,
    );
  }
};

const validateExportInfo = (record: Record<string, unknown>): void => {
  if (!isRecord(record.export_info)) {
    throw new ChatImportError("Missing or invalid 'export_info' field", CHAT_ERROR_CODE.IMPORT_INVALID_FORMAT);
  }

  const exportInfo = record.export_info;
  if (!exportInfo.format_version || typeof exportInfo.format_version !== "string") {
    throw new ChatImportError(
      "Missing or invalid 'export_info.format_version' field",
      CHAT_ERROR_CODE.IMPORT_INVALID_FORMAT,
    );
  }

  if (!zExportFormatVersion.safeParse(exportInfo.format_version).success) {
    throw new ChatImportError(
      `Unsupported format version: ${exportInfo.format_version}. Supported versions: ${SUPPORTED_FORMAT_VERSIONS.join(", ")}`,
      CHAT_ERROR_CODE.IMPORT_UNSUPPORTED_VERSION,
    );
  }
};

const validateSession = (record: Record<string, unknown>): void => {
  if (!isRecord(record.session)) {
    throw new ChatImportError("Missing or invalid 'session' field", CHAT_ERROR_CODE.IMPORT_INVALID_FORMAT);
  }

  const session = record.session;
  if (!session.title || typeof session.title !== "string") {
    throw new ChatImportError("Missing or invalid 'session.title' field", CHAT_ERROR_CODE.IMPORT_INVALID_FORMAT);
  }
};

const validateMessages = (record: Record<string, unknown>): unknown[] => {
  if (!Array.isArray(record.messages)) {
    throw new ChatImportError(
      "Missing or invalid 'messages' field: expected an array",
      CHAT_ERROR_CODE.IMPORT_INVALID_FORMAT,
    );
  }

  if (record.messages.length === 0) {
    throw new ChatImportError("Cannot import empty conversation", CHAT_ERROR_CODE.IMPORT_INVALID_FORMAT);
  }

  for (const [index, message] of record.messages.entries()) {
    validateMessage(message, index);
  }
  return record.messages;
};

const validateMessage = (message: unknown, index: number): void => {
  if (!isRecord(message)) {
    throw new ChatImportError(
      `Invalid message at index ${index}: expected an object`,
      CHAT_ERROR_CODE.IMPORT_INVALID_FORMAT,
    );
  }

  const msg = message;
  if (msg.id !== undefined && msg.id !== null && typeof msg.id !== "string") {
    throw new ChatImportError(
      `Invalid message at index ${index}: id must be a string`,
      CHAT_ERROR_CODE.IMPORT_INVALID_FORMAT,
    );
  }
  if (!msg.role || typeof msg.role !== "string") {
    throw new ChatImportError(
      `Invalid message at index ${index}: missing or invalid 'role' field`,
      CHAT_ERROR_CODE.IMPORT_INVALID_FORMAT,
    );
  }

  const hasContent = typeof msg.content === "string" || (Array.isArray(msg.parts) && msg.parts.length > 0);
  if (!hasContent) {
    throw new ChatImportError(
      `Invalid message at index ${index}: missing or invalid 'content' field`,
      CHAT_ERROR_CODE.IMPORT_INVALID_FORMAT,
    );
  }
};

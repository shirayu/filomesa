import { apiClient } from "@/lib/api-client";
import { exportTemporaryChatApiSessionsExportTempPost } from "@/types/api/sdk.gen";
import type { ChatExportFormat, ExportTemporaryChatRequest } from "@/types/api/types.gen";

export interface ChatTemporaryExport {
  blob: Blob;
  mimeType: string;
  skippedMediaCount: number;
}

export type TemporaryChatExportFailureKind = "deadline" | "network" | "http";

export class TemporaryChatExportFailure extends Error {
  constructor(
    readonly kind: TemporaryChatExportFailureKind,
    readonly status: number | null = null,
  ) {
    super(kind === "deadline" ? "Temporary chat export deadline exceeded" : "Temporary chat export request failed");
    this.name = "TemporaryChatExportFailure";
  }
}

export const TEMPORARY_CHAT_EXPORT_DEADLINE_MS = 120_000;

export const classifyTemporaryChatExportSdkFailure = (
  error: unknown,
  status: number | undefined,
  deadlineExceeded: boolean,
): TemporaryChatExportFailure | null => {
  if (deadlineExceeded) return new TemporaryChatExportFailure("deadline");
  if (status !== undefined && (status < 200 || status >= 300)) {
    return new TemporaryChatExportFailure("http", status);
  }
  if (status === undefined && error instanceof TypeError) {
    return new TemporaryChatExportFailure("network");
  }
  return null;
};

const requestTemporaryChatExport = async (
  request: ExportTemporaryChatRequest,
  format: ChatExportFormat,
  includeMedia: boolean,
): Promise<Awaited<ReturnType<typeof exportTemporaryChatApiSessionsExportTempPost>>> => {
  const controller = new AbortController();
  let deadlineExceeded = false;
  const timeoutId = setTimeout(() => {
    deadlineExceeded = true;
    controller.abort();
  }, TEMPORARY_CHAT_EXPORT_DEADLINE_MS);
  let response: Awaited<ReturnType<typeof exportTemporaryChatApiSessionsExportTempPost>>;
  try {
    response = await exportTemporaryChatApiSessionsExportTempPost({
      client: apiClient,
      body: request,
      query: { format, include_media: includeMedia },
      parseAs: "blob",
      signal: controller.signal,
    });
  } catch (error) {
    if (deadlineExceeded) {
      throw new TemporaryChatExportFailure("deadline");
    }
    const failure = classifyTemporaryChatExportSdkFailure(error, undefined, false);
    if (failure !== null) throw failure;
    throw error;
  } finally {
    clearTimeout(timeoutId);
  }
  const status = response.response?.status;
  if (response.error !== undefined) {
    const failure = classifyTemporaryChatExportSdkFailure(response.error, status, deadlineExceeded);
    if (failure !== null) throw failure;
    throw response.error;
  }
  if (deadlineExceeded) throw new TemporaryChatExportFailure("deadline");
  return response;
};

export const exportTemporaryChat = async (
  request: ExportTemporaryChatRequest,
  format: ChatExportFormat,
  includeMedia: boolean,
): Promise<ChatTemporaryExport> => {
  const response = await requestTemporaryChatExport(request, format, includeMedia);
  const status = response.response?.status;
  if (status !== undefined && (status < 200 || status >= 300)) {
    throw new TemporaryChatExportFailure("http", status);
  }
  const data: unknown = response.data;
  if (!(data instanceof Blob)) {
    throw new Error("Temporary chat export returned no document");
  }

  const expectedMimeType = includeMedia
    ? "application/zip"
    : format === "json"
      ? "application/json"
      : "application/toml";
  const mimeType = response.response?.headers.get("Content-Type")?.split(";", 1)[0]?.trim().toLowerCase();
  if (mimeType !== expectedMimeType) {
    throw new Error("Temporary chat export returned an unexpected MIME type");
  }

  const rawSkippedMediaCount = includeMedia
    ? response.response?.headers.get("X-Chat-Export-Skipped-Media-Count")
    : null;
  const skippedMediaCount =
    rawSkippedMediaCount === null || rawSkippedMediaCount === undefined ? 0 : Number(rawSkippedMediaCount);
  if (!Number.isInteger(skippedMediaCount) || skippedMediaCount < 0) {
    throw new Error("Temporary chat export returned an invalid skipped media count");
  }
  return { blob: data, mimeType, skippedMediaCount };
};

import { EXPORT_ALL_SESSIONS_PAGE_SIZE } from "@/constants/pagination";
import { apiClient } from "@/lib/api-client";
import {
  cancelExportJobApiExportsJobIdCancelPost,
  createExportJobApiExportsPost,
  deleteExportJobApiExportsJobIdDelete,
  downloadExportJobApiExportsJobIdDownloadGet,
  getExportJobStatusApiExportsJobIdGet,
  listExportJobsApiExportsGet,
} from "@/types/api/sdk.gen";
import type { ExportJobCreatedResponse, ExportJobListResponse, ExportJobStatusResponse } from "@/types/api/types.gen";
import type { ExportJobId } from "@/types/semantic-types.gen";

const EXPORT_DOWNLOAD_FILENAME_ERROR = "Export download returned no valid filename";

const decodeFilename = (value: string, isEncoded: boolean): string | null => {
  const decoded = isEncoded
    ? (() => {
        try {
          return decodeURIComponent(value);
        } catch {
          return null;
        }
      })()
    : value;
  if (!decoded) return null;

  const trimmed = decoded.trim();
  const filename = trimmed.startsWith('"') && trimmed.endsWith('"') ? trimmed.slice(1, -1) : trimmed;
  if (
    !filename ||
    filename === "." ||
    filename === ".." ||
    filename.includes("/") ||
    filename.includes("\\") ||
    [...filename].some((character) => character.codePointAt(0)! < 0x20 || character.codePointAt(0) === 0x7f)
  ) {
    return null;
  }
  return filename;
};

export const parseExportDownloadFilename = (contentDisposition: string | null): string | null => {
  if (!contentDisposition) return null;
  const parameters = contentDisposition.split(";").map((part) => part.trim());
  const encodedParameter = parameters.find((part) => part.toLowerCase().startsWith("filename*="));
  if (encodedParameter) {
    const value = encodedParameter.slice(encodedParameter.indexOf("=") + 1).trim();
    const separator = value.indexOf("''");
    const encodedFilename = separator >= 0 ? value.slice(separator + 2) : value;
    const filename = decodeFilename(encodedFilename, true);
    if (filename) return filename;
  }

  const plainParameter = parameters.find((part) => part.toLowerCase().startsWith("filename="));
  if (!plainParameter) return null;
  return decodeFilename(plainParameter.slice(plainParameter.indexOf("=") + 1).trim(), false);
};

export const createExportAllSessionsJob = async (): Promise<ExportJobCreatedResponse> => {
  const response = await createExportJobApiExportsPost({ client: apiClient });
  if (!response.data) {
    throw new Error("Export job creation returned no job");
  }
  return response.data;
};

export const listExportAllSessionsJobs = async (
  offset = 0,
  limit = EXPORT_ALL_SESSIONS_PAGE_SIZE,
  signal?: AbortSignal,
): Promise<ExportJobListResponse> => {
  const response = await listExportJobsApiExportsGet({ client: apiClient, query: { offset, limit }, signal });
  if (!response.data) {
    throw new Error("Export job list returned no data");
  }
  return response.data;
};

export const getExportAllSessionsJobStatus = async (
  jobId: ExportJobId,
  signal?: AbortSignal,
): Promise<ExportJobStatusResponse> => {
  const response = await getExportJobStatusApiExportsJobIdGet({
    client: apiClient,
    path: { job_id: jobId },
    signal,
  });
  if (!response.data) {
    throw new Error("Export job status returned no data");
  }
  return response.data;
};

export const cancelExportAllSessionsJob = async (jobId: ExportJobId): Promise<ExportJobStatusResponse> => {
  const response = await cancelExportJobApiExportsJobIdCancelPost({
    client: apiClient,
    path: { job_id: jobId },
  });
  if (!response.data) {
    throw new Error("Export job cancellation returned no data");
  }
  return response.data;
};

export const deleteExportAllSessionsJob = async (jobId: ExportJobId): Promise<void> => {
  await deleteExportJobApiExportsJobIdDelete({ client: apiClient, path: { job_id: jobId } });
};

export const downloadExportAllSessionsJobWithFilename = async (
  jobId: ExportJobId,
): Promise<{ archive: Blob; filename: string }> => {
  const response = await downloadExportJobApiExportsJobIdDownloadGet({
    client: apiClient,
    path: { job_id: jobId },
    parseAs: "blob",
  });
  const data: unknown = response.data;
  const filename = parseExportDownloadFilename(response.response?.headers.get("Content-Disposition") ?? null);
  if (!(data instanceof Blob) || !filename) {
    throw new Error(EXPORT_DOWNLOAD_FILENAME_ERROR);
  }
  return { archive: data, filename };
};

export const downloadExportAllSessionsJob = async (jobId: ExportJobId): Promise<Blob> => {
  const { archive } = await downloadExportAllSessionsJobWithFilename(jobId);
  return archive;
};

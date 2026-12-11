import { apiClient } from "@/lib/api-client";
import { systemOneApiSystemonePost } from "@/types/api/sdk.gen";
import type { SystemOneRequest, SystemOneResponse } from "@/types/api/types.gen";

/** Stateless System One call; nothing is stored until the chat save of the request/result pair. */
export const runSystemOne = async (body: SystemOneRequest, signal: AbortSignal): Promise<SystemOneResponse> => {
  const response = await systemOneApiSystemonePost({ client: apiClient, body, signal });
  if (!response.data) throw new Error("System One response is missing");
  return response.data;
};

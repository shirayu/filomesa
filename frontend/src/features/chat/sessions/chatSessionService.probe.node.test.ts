import { beforeEach, describe, expect, it, vi } from "vitest";
import { apiClient } from "@/lib/api-client";
import { apiResponse } from "@/test/utils/api-response";
import { buildSessionId, buildSessionRevision, buildSettlementGeneration } from "@/test/utils/semantic-type-builders";
import { probeRuntimeHistoryApiSessionsSessionIdRuntimeHistoryProbeGet } from "@/types/api/sdk.gen";
import { chatSessionService } from "./chatSessionService";

const mockApiClient = vi.hoisted(() => ({ mock: true }));
vi.mock("@/lib/api-client", () => ({ apiClient: mockApiClient }));
vi.mock("@/types/api/sdk.gen", () => ({
  probeRuntimeHistoryApiSessionsSessionIdRuntimeHistoryProbeGet: vi.fn(),
}));

describe("chatSessionService runtime-history probe", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("uses the generated probe SDK and forwards transport cancellation", async () => {
    const sessionId = buildSessionId("session-1");
    const controller = new AbortController();
    const probe = {
      status: "settled" as const,
      revision: buildSessionRevision(5),
      settlement_generation: buildSettlementGeneration(8),
    };
    vi.mocked(probeRuntimeHistoryApiSessionsSessionIdRuntimeHistoryProbeGet).mockResolvedValue(apiResponse(probe));

    await expect(chatSessionService.probeRuntimeHistory(sessionId, controller.signal)).resolves.toEqual(probe);
    expect(probeRuntimeHistoryApiSessionsSessionIdRuntimeHistoryProbeGet).toHaveBeenCalledWith({
      client: apiClient,
      path: { session_id: sessionId },
      signal: controller.signal,
    });
  });
});

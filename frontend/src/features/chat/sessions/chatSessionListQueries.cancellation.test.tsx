import { render, renderHook, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { buildWireModelId } from "@/test/utils/semantic-type-builders";
import { useChatSessions } from "./chatSessionListQueries";
import { chatSessionService } from "./chatSessionService";
import { createListResponse, createTestQueryClient, createWrapper } from "./useChatSessionQueries.test-helpers";

vi.mock("./chatSessionService", () => ({
  chatSessionService: { listSessions: vi.fn() },
}));

vi.mock("@/hooks/useUserSetting", () => ({
  useUserSetting: vi.fn(() => ({ setting: {} })),
}));

vi.mock("@/hooks/auth/authRecoveryService", () => ({
  authRecoveryService: {
    canRecover: vi.fn(() => true),
    recover: vi.fn(),
    setRecoveryEnabled: vi.fn(),
    getAuthSessionGenerationSnapshot: vi.fn(() => 0),
  },
}));

describe("chat session list query request lifetime", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(chatSessionService.listSessions).mockReset();
  });

  it("passes list filters and the query signal to the service", async () => {
    vi.mocked(chatSessionService.listSessions).mockResolvedValueOnce(createListResponse([]));

    const { result } = renderHook(
      () =>
        useChatSessions({
          limit: 20,
          titleQuery: " project ",
          modelId: buildWireModelId("model-a"),
          sort: "title_asc",
        }),
      { wrapper: createWrapper() },
    );

    await waitFor(() => expect(result.current.isSuccess).toBe(true));
    expect(chatSessionService.listSessions).toHaveBeenCalledWith({
      page: 0,
      limit: 20,
      title_query: " project ",
      model_id: buildWireModelId("model-a"),
      sort: "title_asc",
      signal: expect.any(AbortSignal),
    });
  });

  it("keeps a shared request alive until the last same-key consumer unmounts", async () => {
    const queryClient = createTestQueryClient();
    let signal: AbortSignal | undefined;
    vi.mocked(chatSessionService.listSessions).mockImplementation((options) => {
      signal = options?.signal;
      return new Promise(() => undefined);
    });
    // biome-ignore lint/correctness/noComponentHookFactories: This component is scoped to one test fixture.
    const Consumer = () => {
      useChatSessions();
      return null;
    };
    // biome-ignore lint/correctness/noComponentHookFactories: This component is scoped to one test fixture.
    const TestTree = ({ showSecond }: { showSecond: boolean }) => (
      <>
        <Consumer />
        {showSecond ? <Consumer /> : null}
      </>
    );
    const Wrapper = createWrapper(queryClient);
    const rendered = render(
      <Wrapper>
        <TestTree showSecond />
      </Wrapper>,
    );

    await waitFor(() => expect(chatSessionService.listSessions).toHaveBeenCalledTimes(1));
    expect(signal).toBeInstanceOf(AbortSignal);
    rendered.rerender(
      <Wrapper>
        <TestTree showSecond={false} />
      </Wrapper>,
    );
    expect(signal?.aborted).toBe(false);

    rendered.unmount();
    expect(signal?.aborted).toBe(true);
  });
});

import { beforeEach, describe, expect, it, vi } from "vitest";
import { chatCompletionsApiChatCompletionsPost } from "@/types/api/sdk.gen";
import { trustedWireModelId } from "@/types/semantic-types.gen";
import { BEFORE_STREAM_START_REQUEST_SOURCE_MODE } from "@/types/workflow/contracts.gen";
import { TITLE_STOP_PHASES } from "../hooks/titleGenerationStop.fixture";
import { titleGenerationService } from "./titleGenerationService";
import { createMockMessages } from "./titleGenerationService.test.utils";

vi.mock("@/lib/api-client", () => ({ apiClient: { mock: true } }));
vi.mock("@/types/api/sdk.gen", () => ({ chatCompletionsApiChatCompletionsPost: vi.fn() }));

const model = trustedWireModelId("title-model");
const completion = (content: string) => ({
  data: { choices: [{ message: { content } }] },
  request: new Request("https://example.com"),
  response: new Response(),
});

const deferred = () => {
  let resolve!: () => void;
  const promise = new Promise<void>((r) => {
    resolve = r;
  });
  return { promise, resolve };
};

const createLeaseRunner = () => {
  const state = { acquired: 0, released: 0, startGate: deferred() };
  const runner = async (_model: unknown, operation: () => Promise<string | null>) => {
    await state.startGate.promise;
    state.acquired += 1;
    try {
      return await operation();
    } finally {
      state.released += 1;
    }
  };
  return { state, runner };
};

const rejectOnAbort = (signal: AbortSignal | null | undefined) =>
  new Promise<never>((_, reject) => {
    signal?.addEventListener("abort", () => reject(signal.reason));
  });

type Invoke = (signal: AbortSignal, runner: ReturnType<typeof createLeaseRunner>["runner"]) => Promise<unknown>;

const entries: Array<[string, Invoke]> = [
  [
    "generateTitle (workflow preflight lease)",
    (signal, runWithModelLease) =>
      titleGenerationService.generateTitle(createMockMessages(), "prompt", model, {
        conversationModel: model,
        contextMaxChars: 3000,
        sourceMode: BEFORE_STREAM_START_REQUEST_SOURCE_MODE.AUTO,
        automationWorkflows: [],
        runWithModelLease,
        signal,
      }),
  ],
  [
    "generateTitle (caller-side lease)",
    (signal, runWithModelLease) =>
      titleGenerationService.generateTitle(createMockMessages(), "prompt", model, {
        conversationModel: model,
        contextMaxChars: 3000,
        runWithModelLease,
        signal,
      }),
  ],
  [
    "generateMultipleTitles (caller-side lease)",
    (signal, runWithModelLease) =>
      runWithModelLease(model, async () => {
        const titles = await titleGenerationService.generateMultipleTitles(createMockMessages(), "prompt", model, 100, {
          conversationModel: model,
          contextMaxChars: 3000,
          sourceMode: BEFORE_STREAM_START_REQUEST_SOURCE_MODE.MANUAL,
          signal,
        });
        return titles.join("\n");
      }),
  ],
];

describe.each(entries)("title generation Stop: %s", (_name, invoke) => {
  beforeEach(() => {
    vi.mocked(chatCompletionsApiChatCompletionsPost).mockReset();
  });

  it("sends no request when Stop lands while the model starts, and still releases the lease", async () => {
    const { state, runner } = createLeaseRunner();
    const controller = new AbortController();
    const running = invoke(controller.signal, runner);
    const settled = expect(running).rejects.toMatchObject({ name: "AbortError" });

    controller.abort();
    state.startGate.resolve();
    await settled;

    expect(chatCompletionsApiChatCompletionsPost).toHaveBeenCalledTimes(
      TITLE_STOP_PHASES.modelStart.requestSentAfterStop ? 1 : 0,
    );
    expect(state.released).toBe(state.acquired);
    expect(state.released).toBe(TITLE_STOP_PHASES.modelStart.leaseReleased ? 1 : 0);
  });

  it("stops waiting for the HTTP response and releases the lease", async () => {
    const { state, runner } = createLeaseRunner();
    state.startGate.resolve();
    const controller = new AbortController();
    vi.mocked(chatCompletionsApiChatCompletionsPost).mockImplementation((options) => rejectOnAbort(options.signal));
    const running = invoke(controller.signal, runner);
    const settled = expect(running).rejects.toMatchObject({ name: "AbortError" });
    await vi.waitFor(() => expect(chatCompletionsApiChatCompletionsPost).toHaveBeenCalled());

    controller.abort();
    await settled;

    expect(chatCompletionsApiChatCompletionsPost).toHaveBeenCalledTimes(
      TITLE_STOP_PHASES.httpWait.requestSentAfterStop ? 1 : 0,
    );
    expect(vi.mocked(chatCompletionsApiChatCompletionsPost).mock.calls[0]?.[0]).toMatchObject({
      signal: controller.signal,
    });
    expect(state.released).toBe(TITLE_STOP_PHASES.httpWait.leaseReleased ? 1 : 0);
  });

  it("discards a response that arrives after Stop", async () => {
    const { state, runner } = createLeaseRunner();
    state.startGate.resolve();
    const controller = new AbortController();
    vi.mocked(chatCompletionsApiChatCompletionsPost).mockImplementation(async () => {
      controller.abort();
      return completion("Late title");
    });

    await expect(invoke(controller.signal, runner)).rejects.toMatchObject({ name: "AbortError" });

    expect(state.released).toBe(TITLE_STOP_PHASES.lateResponse.leaseReleased ? 1 : 0);
  });

  it("keeps non-abort failures as ordinary errors", async () => {
    const { state, runner } = createLeaseRunner();
    state.startGate.resolve();
    const controller = new AbortController();
    const networkError = new TypeError("Failed to fetch");
    vi.mocked(chatCompletionsApiChatCompletionsPost).mockRejectedValue(networkError);

    await expect(invoke(controller.signal, runner)).rejects.toBe(networkError);

    expect(controller.signal.aborted).toBe(false);
    expect(state.released).toBe(1);
  });
});

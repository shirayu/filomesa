import { act, renderHook } from "@testing-library/react";
import type { ReactNode } from "react";
import { useState } from "react";
import { I18nextProvider } from "react-i18next";
import { beforeEach, describe, expect, it, vi } from "vitest";
import i18n from "@/lib/i18n";
import { testProviderDraftModelApiAdminProvidersTestsPost } from "@/types/api/sdk.gen";
import type {
  ProviderDraftModelTestRequestWritable,
  ProviderDraftModelTestResponse,
  ProviderDraftModelTestSuccessResponse,
} from "@/types/api/types.gen";
import { ClientDetailedError } from "@/types/errors";
import { trustedDurationSeconds } from "@/types/semantic-types.gen";
import type { ModelTestState } from "../components/ProviderModelTestSection";
import { type ProviderConnectionFields, useProviderModelTest } from "./useProviderModelTest";

const handleError = vi.hoisted(() => vi.fn());
const handleSuccess = vi.hoisted(() => vi.fn());

vi.mock("@/hooks/api/useApiErrorHandler", () => ({
  useApiErrorHandler: () => ({
    handleError,
    handleSuccess,
    extractErrorMessage: (error: unknown, fallback: string) => {
      if (error instanceof ClientDetailedError) {
        return { source: "client", code: error.code, message: `translated:${error.code}`, retryable: false };
      }
      return error instanceof Error ? error.message : fallback;
    },
  }),
}));

vi.mock("@/types/api/sdk.gen", () => ({
  testProviderDraftModelApiAdminProvidersTestsPost: vi.fn(),
}));

const request: ProviderDraftModelTestRequestWritable = {
  provider_type: "llama_swap",
  base_url: "http://localhost:9090/v1",
};

const response = (
  overrides: Partial<ProviderDraftModelTestSuccessResponse> = {},
): ProviderDraftModelTestSuccessResponse => ({
  models: [],
  warnings: [],
  model_test_status: "success",
  model_test_error_code: null,
  llama_swap_compatibility: null,
  ...overrides,
});

const connection: ProviderConnectionFields = {
  providerType: "llama_swap",
  baseUrl: "http://localhost:9090/v1",
  managementUrl: "",
  apiKey: "",
  timeoutSeconds: trustedDurationSeconds(30),
};

const compatibility = (
  overrides: Partial<NonNullable<ProviderDraftModelTestSuccessResponse["llama_swap_compatibility"]>> = {},
): NonNullable<ProviderDraftModelTestSuccessResponse["llama_swap_compatibility"]> => ({
  actual_version: "v999",
  eligibility: "supported",
  minimum_supported_version: "v999",
  reason: null,
  ...overrides,
});

const wrapper = ({ children }: { children: ReactNode }) => <I18nextProvider i18n={i18n}>{children}</I18nextProvider>;

const runTest = async (data: ProviderDraftModelTestResponse) => {
  vi.mocked(testProviderDraftModelApiAdminProvidersTestsPost).mockResolvedValue({ data, error: undefined });
  const states: ModelTestState[] = [];
  const { result } = renderHook(
    () =>
      useProviderModelTest({
        open: true,
        sessionVersion: 1,
        isCurrentSession: () => true,
        connection,
        buildRequest: () => request,
        setModelTestState: (next) => {
          states.push(typeof next === "function" ? next({ status: "idle" }) : next);
        },
      }),
    { wrapper },
  );
  await act(async () => {
    await result.current.handleTestModels();
  });
  return states;
};

describe("useProviderModelTest", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it.each([
    "error.provider.draftTestTimeout",
    "error.provider.draftTestUpstreamUnavailable",
    "error.provider.draftTestMalformedResponse",
  ] as const)("renders a structured %s model failure as an error without success notifications", async (code) => {
    const states = await runTest({
      models: [],
      warnings: [],
      model_test_status: "error",
      model_test_error_code: code,
      llama_swap_compatibility: {
        actual_version: "v263",
        eligibility: "supported",
        minimum_supported_version: "v263",
        reason: null,
      },
    });

    expect(states.at(-1)).toEqual({
      status: "error",
      message: `translated:${code}`,
      compatibility: compatibility({ actual_version: "v263", minimum_supported_version: "v263" }),
    });
    expect(states.map((state) => state.status)).not.toContain("empty");
    expect(handleSuccess).not.toHaveBeenCalled();
    expect(handleError).toHaveBeenCalledTimes(1);
    const reported = handleError.mock.calls[0]?.[0];
    expect(reported).toBeInstanceOf(ClientDetailedError);
    expect(reported.code).toBe(code);
  });

  it("keeps successful and empty results on the success path", async () => {
    const empty = await runTest(response({}));
    expect(empty.at(-1)).toEqual({ status: "empty", compatibility: null });
    expect(handleSuccess).toHaveBeenCalledTimes(1);

    const success = await runTest(response({ models: [{ id: "model-a" }] }));
    expect(success.at(-1)).toEqual({ status: "success", models: [{ id: "model-a" }], compatibility: null });
    expect(handleError).not.toHaveBeenCalled();
  });
  it.each(["supported", "unsupported", "unknown"] as const)(
    "keeps %s compatibility independent of model success, empty, partial, and error outcomes",
    async (eligibility) => {
      const compat = compatibility({ eligibility, reason: eligibility === "unknown" ? "version_timeout" : null });
      const success = await runTest(response({ models: [{ id: "m" }], llama_swap_compatibility: compat }));
      expect(success.at(-1)).toMatchObject({ status: "success", compatibility: compat });
      const empty = await runTest(response({ llama_swap_compatibility: compat }));
      expect(empty.at(-1)).toMatchObject({ status: "empty", compatibility: compat });
      const partial = await runTest(
        response({ models: [{ id: "m" }], warnings: ["model_entry_skipped"], llama_swap_compatibility: compat }),
      );
      expect(partial.at(-1)).toMatchObject({ status: "partial", compatibility: compat });
      const failed = await runTest({
        models: [],
        warnings: [],
        model_test_status: "error",
        model_test_error_code: "error.provider.draftTestTimeout",
        llama_swap_compatibility: compat,
      });
      expect(failed.at(-1)).toMatchObject({ status: "error", compatibility: compat });
    },
  );

  it("reports a transport error without compatibility", async () => {
    vi.mocked(testProviderDraftModelApiAdminProvidersTestsPost).mockRejectedValue(new Error("boom"));
    const states: ModelTestState[] = [];
    const { result } = renderHook(
      () =>
        useProviderModelTest({
          open: true,
          sessionVersion: 1,
          isCurrentSession: () => true,
          connection,
          buildRequest: () => request,
          setModelTestState: (next) => {
            states.push(typeof next === "function" ? next({ status: "idle" }) : next);
          },
        }),
      { wrapper },
    );
    await act(async () => {
      await result.current.handleTestModels();
    });
    expect(states.at(-1)).toEqual({ status: "error", message: "boom", compatibility: null });
  });

  describe("draft attribution", () => {
    interface Deferred {
      resolve: (data: ProviderDraftModelTestResponse) => void;
    }

    const setup = () => {
      const pending: Deferred[] = [];
      const currentSession = { value: 1 };
      vi.mocked(testProviderDraftModelApiAdminProvidersTestsPost).mockImplementation(
        () =>
          new Promise<{ data: ProviderDraftModelTestResponse; error: undefined }>((resolve) => {
            pending.push({ resolve: (data) => resolve({ data, error: undefined }) });
          }),
      );
      const hook = renderHook(
        ({ conn, sessionVersion }: { conn: ProviderConnectionFields; sessionVersion: number }) => {
          const [state, setState] = useState<ModelTestState>({ status: "idle" });
          currentSession.value = sessionVersion;
          const test = useProviderModelTest({
            open: true,
            sessionVersion,
            isCurrentSession: (version) => version === currentSession.value,
            connection: conn,
            buildRequest: () => request,
            setModelTestState: setState,
          });
          return { state, ...test };
        },
        { wrapper, initialProps: { conn: connection, sessionVersion: 1 } },
      );
      return { pending, hook };
    };

    it.each([
      ["provider type", { providerType: "openai_compatible" }],
      ["base url", { baseUrl: "http://other/v1" }],
      ["management url", { managementUrl: "http://other" }],
      ["api key", { apiKey: "secret" }],
      ["timeout", { timeoutSeconds: trustedDurationSeconds(99) }],
    ] as const)("resets a completed result when %s changes", async (_label, change) => {
      const { pending, hook } = setup();
      await act(async () => {
        const run = hook.result.current.handleTestModels();
        pending[0]?.resolve(response({ llama_swap_compatibility: compatibility() }));
        await run;
      });
      expect(hook.result.current.state.status).toBe("empty");
      hook.rerender({ conn: { ...connection, ...change }, sessionVersion: 1 });
      expect(hook.result.current.state).toEqual({ status: "idle" });
    });

    it("keeps a completed result when connection fields are unchanged", async () => {
      const { pending, hook } = setup();
      await act(async () => {
        const run = hook.result.current.handleTestModels();
        pending[0]?.resolve(response());
        await run;
      });
      hook.rerender({ conn: { ...connection }, sessionVersion: 1 });
      expect(hook.result.current.state.status).toBe("empty");
    });

    it("rejects a response, error, and notification after a draft change, even when changed back", async () => {
      const { pending, hook } = setup();
      let run: Promise<void> = Promise.resolve();
      act(() => {
        run = hook.result.current.handleTestModels();
      });
      hook.rerender({ conn: { ...connection, baseUrl: "http://other/v1" }, sessionVersion: 1 });
      hook.rerender({ conn: connection, sessionVersion: 1 });
      await act(async () => {
        pending[0]?.resolve(response({ models: [{ id: "old" }], llama_swap_compatibility: compatibility() }));
        await run;
      });
      expect(hook.result.current.state).toEqual({ status: "idle" });
      expect(handleSuccess).not.toHaveBeenCalled();
    });

    it("lets a newer request win when the older one finishes last", async () => {
      const { pending, hook } = setup();
      let first: Promise<void> = Promise.resolve();
      let second: Promise<void> = Promise.resolve();
      act(() => {
        first = hook.result.current.handleTestModels();
      });
      act(() => {
        second = hook.result.current.handleTestModels();
      });
      await act(async () => {
        pending[1]?.resolve(response({ models: [{ id: "new" }] }));
        await second;
      });
      await act(async () => {
        pending[0]?.resolve(response({ models: [{ id: "old" }] }));
        await first;
      });
      expect(hook.result.current.state).toMatchObject({ status: "success", models: [{ id: "new" }] });
    });

    it("rejects results from a previous dialog session", async () => {
      const { pending, hook } = setup();
      let run: Promise<void> = Promise.resolve();
      act(() => {
        run = hook.result.current.handleTestModels();
      });
      hook.rerender({ conn: connection, sessionVersion: 2 });
      await act(async () => {
        pending[0]?.resolve(response({ llama_swap_compatibility: compatibility() }));
        await run;
      });
      expect(hook.result.current.state.status).toBe("loading");
    });
  });
});

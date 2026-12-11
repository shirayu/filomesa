import { renderHook } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { CACHE_KEYS } from "@/constants/cache";
import { buildWorkflowId, buildWorkflowPresetId } from "@/test/utils/semantic-type-builders";
import { createTestConfigCapture } from "@/test/utils/test-utils";
import { useImportWorkflowPreset, useUpdateWorkflowPreset, useWorkflowPresets } from "./useWorkflowPresets";

const mockUseApiQuery = vi.fn();
const mockUseApiMutation = vi.fn();
const mockQueryClient = { invalidateQueries: vi.fn() };

vi.mock("@/hooks/api/useApiQuery", () => ({
  useApiQuery: (config: unknown) => mockUseApiQuery(config),
}));

vi.mock("@/hooks/api/useApiMutation", () => ({
  useApiMutation: (config: unknown) => mockUseApiMutation(config),
}));
vi.mock("@tanstack/react-query", () => ({ useQueryClient: () => mockQueryClient }));

const mockListWorkflowPresets = vi.fn();
const mockImportWorkflowPreset = vi.fn();
const mockUpdateWorkflowPreset = vi.fn();

vi.mock("@/types/api/sdk.gen", () => ({
  listWorkflowPresetsApiWorkflowsPresetsGet: (...args: unknown[]) => mockListWorkflowPresets(...args),
  importWorkflowPresetApiWorkflowsPresetsPresetIdImportPost: (...args: unknown[]) => mockImportWorkflowPreset(...args),
  updateWorkflowPresetApiWorkflowsPresetsUpdatePost: (...args: unknown[]) => mockUpdateWorkflowPreset(...args),
}));

vi.mock("@/lib/api-client", () => ({
  apiClient: { name: "api-client" },
}));

vi.mock("react-i18next", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-i18next")>()),
  useTranslation: () => ({
    t: (key: string) => key,
  }),
}));

describe("useWorkflowPresets", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("configures presets query with correct cache key and returns response data", async () => {
    const response = { presets: [{ preset_id: "ui/reply", category: "ui", name: "Reply", description: null }] };
    const configCapture = createTestConfigCapture<{
      queryKey: unknown;
      queryFn: () => Promise<typeof response>;
    }>();
    mockUseApiQuery.mockImplementation(configCapture.capture);
    mockListWorkflowPresets.mockResolvedValue({ data: response });

    renderHook(() => useWorkflowPresets());

    const config = configCapture.get();

    expect(mockUseApiQuery).toHaveBeenCalledWith(
      expect.objectContaining({ queryKey: [...CACHE_KEYS.WORKFLOW_PRESETS], queryFn: expect.any(Function) }),
    );
    await expect(config.queryFn()).resolves.toEqual(response);
    expect(mockListWorkflowPresets).toHaveBeenCalledWith({ client: { name: "api-client" } });
  });

  it("can disable the presets query for hidden dialogs", () => {
    mockUseApiQuery.mockImplementation((config) => config);

    renderHook(() => useWorkflowPresets({ enabled: false }));

    expect(mockUseApiQuery).toHaveBeenCalledWith(expect.objectContaining({ enabled: false }));
  });

  it("surfaces list API errors", async () => {
    const error = new Error("network error");
    const configCapture = createTestConfigCapture<{ queryFn: () => Promise<unknown> }>();
    mockUseApiQuery.mockImplementation(configCapture.capture);
    mockListWorkflowPresets.mockRejectedValue(error);

    renderHook(() => useWorkflowPresets());
    const config = configCapture.get();

    expect(mockUseApiQuery).toHaveBeenCalledWith(expect.objectContaining({ queryFn: expect.any(Function) }));

    await expect(config.queryFn()).rejects.toBe(error);
  });
});

describe("useImportWorkflowPreset", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("configures import mutation with correct messages and calls API with preset_id", async () => {
    const response = { workflow: { id: "new-uuid", name: "Reply" } };
    const configCapture = createTestConfigCapture<{
      mutationFn: (presetId: string) => Promise<typeof response>;
      successMessage: string;
      failurePolicy: unknown;
    }>();
    mockUseApiMutation.mockImplementation(configCapture.capture);
    mockImportWorkflowPreset.mockResolvedValue({ data: response });

    renderHook(() => useImportWorkflowPreset());

    const config = configCapture.get();

    expect(mockUseApiMutation).toHaveBeenCalledWith(
      expect.objectContaining({
        mutationFn: expect.any(Function),
        successMessage: "chat.parameters.workflows.presets.importSuccess",
        failurePolicy: {
          kind: "report",
          source: "workflow",
          operationMessage: "chat.parameters.workflows.presets.importError",
          dedupeScope: "workflow-preset-import",
        },
      }),
    );
    await expect(config.mutationFn("ui/reply")).resolves.toEqual(response);
    expect(mockImportWorkflowPreset).toHaveBeenCalledWith({
      client: { name: "api-client" },
      path: { preset_id: "ui/reply" },
    });
  });

  it("calls onSuccess callback when import succeeds", async () => {
    const onSuccess = vi.fn();
    const configCapture = createTestConfigCapture<{ onSuccess: () => void }>();
    mockUseApiMutation.mockImplementation(configCapture.capture);

    renderHook(() => useImportWorkflowPreset(onSuccess));
    const config = configCapture.get();

    expect(mockUseApiMutation).toHaveBeenCalledWith(expect.objectContaining({ onSuccess: expect.any(Function) }));
    config.onSuccess();

    expect(onSuccess).toHaveBeenCalledOnce();
  });

  it("does not throw when no onSuccess is provided", () => {
    const configCapture = createTestConfigCapture<{ onSuccess: () => void }>();
    mockUseApiMutation.mockImplementation(configCapture.capture);

    renderHook(() => useImportWorkflowPreset());
    const config = configCapture.get();

    expect(mockUseApiMutation).toHaveBeenCalledWith(expect.objectContaining({ onSuccess: expect.any(Function) }));
    expect(() => config.onSuccess()).not.toThrow();
  });

  it("surfaces import API errors", async () => {
    const error = new Error("import failed");
    const configCapture = createTestConfigCapture<{ mutationFn: (presetId: string) => Promise<unknown> }>();
    mockUseApiMutation.mockImplementation(configCapture.capture);
    mockImportWorkflowPreset.mockRejectedValue(error);

    renderHook(() => useImportWorkflowPreset());
    const config = configCapture.get();

    expect(mockUseApiMutation).toHaveBeenCalledWith(expect.objectContaining({ mutationFn: expect.any(Function) }));
    await expect(config.mutationFn("ui/reply")).rejects.toBe(error);
  });
});

describe("useUpdateWorkflowPreset", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("updates the selected installation with its revision and invalidates shared preset metadata", async () => {
    const response = { workflow: { id: "workflow-1" } };
    const configCapture = createTestConfigCapture<{
      mutationFn: (input: {
        preset_id: string;
        workflow_id: string;
        expected_updated_at: string;
        confirmed_fingerprint?: string;
      }) => Promise<typeof response>;
      onSuccess: () => void;
    }>();
    mockUseApiMutation.mockImplementation(configCapture.capture);
    mockUpdateWorkflowPreset.mockResolvedValue({ data: response });

    renderHook(() => useUpdateWorkflowPreset());

    const config = configCapture.get();
    const input = {
      preset_id: buildWorkflowPresetId("ui/reply"),
      workflow_id: buildWorkflowId("workflow-1"),
      expected_updated_at: "2026-11-13T00:00:00Z",
      confirmed_fingerprint: "confirmed-fingerprint",
    };
    await expect(config.mutationFn(input)).resolves.toEqual(response);
    expect(mockUpdateWorkflowPreset).toHaveBeenCalledWith({ client: { name: "api-client" }, body: input });

    config.onSuccess();
    expect(mockQueryClient.invalidateQueries).toHaveBeenCalledWith({ queryKey: [...CACHE_KEYS.WORKFLOW_PRESETS] });
  });
});

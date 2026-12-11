import userEvent from "@testing-library/user-event";
import type { ComponentProps, ReactNode } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { render, screen, waitFor, within } from "@/test/utils/test-utils";
import { trustedModelAnnotationKey, trustedModelMatchKey } from "@/types/semantic-types.gen";
import type { ModelCatalogViewModel } from "../hooks/useModelCatalog";
import { ModelTransferPanel } from "./ModelTransferPanel";

type MockVirtualizerProps = {
  children?: ReactNode | ((item: unknown, index: number) => ReactNode);
  data?: readonly unknown[];
};

vi.mock("virtua", () => ({
  VList: ({ children, data, ...props }: MockVirtualizerProps & Record<string, unknown>) => {
    const renderedChildren = typeof children === "function" ? data?.map(children) : children;
    return <div {...props}>{renderedChildren}</div>;
  },
}));

const mockCopyAnnotations = vi.fn();
const mockHandleSuccess = vi.fn();
const mockHandleError = vi.fn();
const mockUpdatePreference = vi.fn();

vi.mock("@/hooks/api/useApiErrorHandler", () => ({
  useApiErrorHandler: () => ({
    handleSuccess: mockHandleSuccess,
    handleError: mockHandleError,
  }),
}));

vi.mock("@/hooks/useUserSetting", () => ({
  useUserSetting: () => ({}),
}));

vi.mock("@/hooks/useSettingMutations", () => ({
  useSettingMutations: () => ({
    updateModelUserMetadata: mockUpdatePreference,
  }),
}));

vi.mock("../hooks/useModelTransfer", () => ({
  useModelTransfer: () => ({
    copyAnnotations: mockCopyAnnotations,
    isCopying: false,
  }),
}));

const sourceKey = trustedModelAnnotationKey("mk1:source:aaaaaaaaaaaa");
const targetKey = trustedModelAnnotationKey("mk1:target:bbbbbbbbbbbb");
const secondTargetKey = trustedModelAnnotationKey("mk1:target2:cccccccccccc");

const viewModel: ModelCatalogViewModel = {
  labelDefinitions: [],
  labelGroupDefinitions: [],
  partialErrors: [],
  annotationMergeCandidates: [
    {
      source_canonical_model_key: sourceKey,
      target_canonical_model_key: targetKey,
      source_model_match_key: trustedModelMatchKey("mm1:source"),
      target_model_match_key: trustedModelMatchKey("mm1:target"),
      source_display_name: "Old Model",
      target_display_name: "New Model",
      reason: "same_match_key",
      confidence: "high",
    },
  ],
  items: [
    {
      canonicalModelKey: sourceKey,
      modelMatchKey: trustedModelMatchKey("mm1:source"),
      displayName: "Old Model",
      available: false,
      annotation: { notes: "keep" },
      labels: [],
      providerAppearances: [],
      providerNames: ["Local"],
      source: {
        canonical_model_key: sourceKey,
        model_match_key: trustedModelMatchKey("mm1:source"),
        display_name: "Old Model",
        available: false,
        provider_appearances: [],
      },
    },
    {
      canonicalModelKey: targetKey,
      modelMatchKey: trustedModelMatchKey("mm1:target"),
      displayName: "New Model",
      available: true,
      annotation: null,
      labels: [],
      providerAppearances: [],
      providerNames: ["OpenAI"],
      source: {
        canonical_model_key: targetKey,
        model_match_key: trustedModelMatchKey("mm1:target"),
        display_name: "New Model",
        available: true,
        provider_appearances: [],
      },
    },
    {
      canonicalModelKey: secondTargetKey,
      modelMatchKey: trustedModelMatchKey("mm1:target2"),
      displayName: "Second Model",
      available: true,
      annotation: { favorite: true },
      labels: [],
      providerAppearances: [],
      providerNames: ["OpenAI"],
      source: {
        canonical_model_key: secondTargetKey,
        model_match_key: trustedModelMatchKey("mm1:target2"),
        display_name: "Second Model",
        available: true,
        provider_appearances: [],
      },
    },
  ],
};

const renderPanel = (
  mode: "copy" | "orphans" = "copy",
  refreshCatalog = vi.fn().mockResolvedValue(undefined),
  props: Partial<ComponentProps<typeof ModelTransferPanel>> = {},
) => {
  render(
    <ModelTransferPanel
      viewModel={viewModel}
      isLoading={false}
      error={null}
      refreshCatalog={refreshCatalog}
      mode={mode}
      {...props}
    />,
  );
  return { refreshCatalog };
};

describe("ModelTransferPanel", () => {
  beforeEach(() => {
    mockCopyAnnotations.mockReset();
    mockHandleSuccess.mockReset();
    mockHandleError.mockReset();
    mockUpdatePreference.mockReset();
  });

  it("copies saved annotations to multiple active models", async () => {
    const user = userEvent.setup();
    const { refreshCatalog } = renderPanel("copy");
    mockCopyAnnotations.mockResolvedValue({
      source_canonical_model_key: sourceKey,
      source_kind: "isolated",
      copied_targets: [
        {
          target_canonical_model_key: targetKey,
          target_annotation_fields: ["alias", "notes", "label_ids", "favorite"],
        },
        {
          target_canonical_model_key: secondTargetKey,
          target_annotation_fields: ["alias", "notes", "label_ids", "favorite"],
        },
      ],
    });

    expect(screen.getByRole("heading", { level: 2, name: "Copy annotations" })).toBeInTheDocument();
    expect(screen.queryByRole("table")).not.toBeInTheDocument();

    await user.click(screen.getAllByRole("combobox")[0]);
    await user.click(screen.getByRole("option", { name: "Old Model (not available)" }));
    await user.click(screen.getByText("New Model"));
    await user.click(screen.getByRole("checkbox", { name: "Select Second Model as a destination" }));
    await user.click(screen.getByRole("button", { name: "Review" }));
    await user.click(screen.getByRole("button", { name: "Copy annotations" }));

    await waitFor(() => {
      expect(mockCopyAnnotations).toHaveBeenCalledWith({
        source_canonical_model_key: sourceKey,
        target_canonical_model_keys: [targetKey, secondTargetKey],
        source_kind: "isolated",
        fields: ["alias", "notes", "label_ids", "favorite"],
        conflict_policy: "merge",
      });
      expect(refreshCatalog).toHaveBeenCalledTimes(1);
    });
  });

  it("keeps selected destinations when the search filter changes", async () => {
    const user = userEvent.setup();
    const { refreshCatalog } = renderPanel("copy");
    mockCopyAnnotations.mockResolvedValue({
      source_canonical_model_key: sourceKey,
      source_kind: "isolated",
      copied_targets: [
        {
          target_canonical_model_key: targetKey,
          target_annotation_fields: ["alias", "notes", "label_ids", "favorite"],
        },
        {
          target_canonical_model_key: secondTargetKey,
          target_annotation_fields: ["alias", "notes", "label_ids", "favorite"],
        },
      ],
    });

    await user.click(screen.getAllByRole("combobox")[0]);
    await user.click(screen.getByRole("option", { name: "Old Model (not available)" }));
    await user.type(screen.getByPlaceholderText("Search destinations"), "New");
    await user.click(screen.getByRole("checkbox", { name: "Select New Model as a destination" }));
    await user.clear(screen.getByPlaceholderText("Search destinations"));
    await user.type(screen.getByPlaceholderText("Search destinations"), "Second");
    await user.click(screen.getByRole("checkbox", { name: "Select Second Model as a destination" }));
    await user.click(screen.getByRole("button", { name: "Review" }));
    await user.click(screen.getByRole("button", { name: "Copy annotations" }));

    await waitFor(() => {
      expect(mockCopyAnnotations).toHaveBeenCalledWith({
        source_canonical_model_key: sourceKey,
        target_canonical_model_keys: [targetKey, secondTargetKey],
        source_kind: "isolated",
        fields: ["alias", "notes", "label_ids", "favorite"],
        conflict_policy: "merge",
      });
      expect(refreshCatalog).toHaveBeenCalledTimes(1);
    });
  });

  it("clears the destination filter and restores matching destinations", async () => {
    const user = userEvent.setup();
    renderPanel("copy");

    await user.click(screen.getAllByRole("combobox")[0]);
    await user.click(screen.getByRole("option", { name: "Old Model (not available)" }));
    const search = screen.getByPlaceholderText("Search destinations");
    await user.type(search, "New");
    expect(screen.queryByRole("checkbox", { name: "Select Second Model as a destination" })).not.toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Clear search" }));

    expect(search).toHaveValue("");
    expect(screen.getByRole("checkbox", { name: "Select Second Model as a destination" })).toBeInTheDocument();
  });

  it("requests copy annotations navigation from saved-only rows and suggestions", async () => {
    const user = userEvent.setup();
    const onCopyAnnotationsRequest = vi.fn();
    renderPanel("orphans", vi.fn().mockResolvedValue(undefined), { onCopyAnnotationsRequest });

    await user.click(screen.getByRole("button", { name: "Copy" }));
    expect(onCopyAnnotationsRequest).toHaveBeenLastCalledWith(sourceKey, undefined);

    await user.click(screen.getByRole("button", { name: "Review suggested copy" }));
    expect(onCopyAnnotationsRequest).toHaveBeenLastCalledWith(sourceKey, targetKey);
  });

  it("applies initial source and target keys in copy mode", async () => {
    renderPanel("copy", vi.fn().mockResolvedValue(undefined), {
      initialSelection: { initialSourceKey: sourceKey, initialTargetKey: targetKey },
    });

    expect(screen.getByText("Old Model (not available)")).toBeInTheDocument();
    expect(screen.getByRole("checkbox", { name: "Select New Model as a destination" })).toBeChecked();
    expect(screen.getByRole("button", { name: "Review" })).toBeEnabled();
  });

  it("deletes selected saved-only annotations through user preferences", async () => {
    const user = userEvent.setup();
    const { refreshCatalog } = renderPanel("orphans");
    mockUpdatePreference.mockResolvedValue(undefined);

    const bulkModeSwitch = screen.getByRole("switch", { name: "Bulk delete mode" });
    expect(screen.queryByRole("checkbox", { name: "Select saved annotations for Old Model" })).not.toBeInTheDocument();
    await user.click(bulkModeSwitch);

    expect(screen.getByRole("button", { name: "Delete selected" })).toBeDisabled();
    await user.click(screen.getByText("Old Model"));
    expect(screen.getByRole("button", { name: "Delete selected" })).toBeEnabled();
    await user.click(screen.getByRole("button", { name: "Delete selected" }));
    const dialog = screen.getByRole("alertdialog");
    await user.click(within(dialog).getByRole("button", { name: "Delete" }));

    await waitFor(() => {
      expect(mockUpdatePreference).toHaveBeenCalledWith({
        delete_model_preference_keys: [sourceKey],
      });
      expect(refreshCatalog).toHaveBeenCalledTimes(1);
    });
    await waitFor(() => expect(bulkModeSwitch).not.toBeChecked());
  });

  it("selects and deselects all saved-only annotations via the header checkbox", async () => {
    const user = userEvent.setup();
    renderPanel("orphans");

    await user.click(screen.getByRole("switch", { name: "Bulk delete mode" }));
    const selectAllCheckbox = screen.getByRole("checkbox", { name: "Select all saved annotations" });
    expect(selectAllCheckbox).not.toBeChecked();

    await user.click(selectAllCheckbox);
    expect(selectAllCheckbox).toBeChecked();
    expect(screen.getByRole("checkbox", { name: "Select saved annotations for Old Model" })).toBeChecked();
    expect(screen.getByRole("button", { name: "Delete selected" })).toBeEnabled();

    await user.click(selectAllCheckbox);
    expect(selectAllCheckbox).not.toBeChecked();
    expect(screen.getByRole("checkbox", { name: "Select saved annotations for Old Model" })).not.toBeChecked();
    expect(screen.getByRole("button", { name: "Delete selected" })).toBeDisabled();
  });

  it("clears saved-only selection when the visible filter changes", async () => {
    const user = userEvent.setup();
    renderPanel("orphans");

    await user.click(screen.getByRole("switch", { name: "Bulk delete mode" }));
    await user.click(screen.getByText("Old Model"));
    expect(screen.getByRole("button", { name: "Delete selected" })).toBeEnabled();

    await user.type(screen.getByPlaceholderText("Search saved annotations"), "zzz");
    expect(screen.getByRole("button", { name: "Delete selected" })).toBeDisabled();
  });
});

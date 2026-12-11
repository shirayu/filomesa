import { fireEvent, screen, waitFor } from "@testing-library/react";
import { toast } from "sonner";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { useNotificationHistory } from "@/features/notifications/NotificationProvider";
import { buildErrorId } from "@/test/utils/semantic-type-builders";
import { render } from "@/test/utils/test-utils";
import { requireHtmlElement } from "@/test/utils/typed-test-fixtures";
import { VALIDATION_ERROR_CODE } from "@/types/api/contracts.gen";
import type { ErrorResponse } from "@/types/api/types.gen";
import { trustedModelLabelGroupId, trustedModelLabelId } from "@/types/semantic-types.gen";
import type { ModelCatalogViewModel } from "../hooks/useModelCatalog";
import { ModelLibraryLabelGroupsTab } from "./ModelLibraryLabelGroupsTab";

const mockUpdatePreference = vi.fn();
const mockRefreshCatalog = vi.fn();

vi.mock("sonner", () => ({
  toast: {
    success: vi.fn(),
    warning: vi.fn(),
    error: vi.fn(),
    info: vi.fn(),
  },
}));

let mockCatalogState: {
  viewModel: ModelCatalogViewModel;
  isLoading: boolean;
  error: unknown;
  refreshCatalog: typeof mockRefreshCatalog;
};

vi.mock("@/hooks/useUserSetting", () => ({
  useUserSetting: () => ({}),
}));

vi.mock("@/hooks/useSettingMutations", () => ({
  useSettingMutations: () => ({
    updateModelUserMetadata: mockUpdatePreference,
  }),
}));

vi.mock("../hooks/useModelCatalog", () => ({
  useModelCatalog: () => mockCatalogState,
}));

const fastLabelId = trustedModelLabelId("ml_fast");
const speedGroupId = trustedModelLabelGroupId("mlg_speed");
const qualityGroupId = trustedModelLabelGroupId("mlg_quality");

const NotificationHistoryProbe = () => (
  <output data-testid="notification-history">{JSON.stringify(useNotificationHistory())}</output>
);

const defaultViewModel: ModelCatalogViewModel = {
  labelDefinitions: [{ label_id: fastLabelId, name: "Fast", icon: "F", group_id: speedGroupId }],
  labelGroupDefinitions: [{ group_id: speedGroupId, name: "Speed", color: "#2563eb" }],
  partialErrors: [],
  annotationMergeCandidates: [],
  items: [],
};

describe("ModelLibraryLabelGroupsTab", () => {
  beforeEach(() => {
    mockUpdatePreference.mockReset();
    mockRefreshCatalog.mockReset();
    mockCatalogState = {
      viewModel: defaultViewModel,
      isLoading: false,
      error: null,
      refreshCatalog: mockRefreshCatalog,
    };
  });

  it("renders the label groups workspace", () => {
    render(<ModelLibraryLabelGroupsTab />);

    expect(screen.getByRole("heading", { name: "Label Groups" })).toBeInTheDocument();
    expect(screen.getByText("1 labels")).toBeInTheDocument();
    expect(screen.getByDisplayValue("Speed")).toBeInTheDocument();
  });

  it("creates label groups with generated group ids", async () => {
    mockUpdatePreference.mockResolvedValue(undefined);
    mockRefreshCatalog.mockResolvedValue(undefined);
    render(<ModelLibraryLabelGroupsTab />);

    fireEvent.change(screen.getByPlaceholderText("Group name"), { target: { value: "Quality" } });
    fireEvent.click(screen.getByRole("button", { name: /Create group/ }));

    await waitFor(() => expect(mockUpdatePreference).toHaveBeenCalledTimes(1));
    const body = mockUpdatePreference.mock.calls[0][0];
    const [groupId, group] = Object.entries(body.model_label_group_definitions)[0];
    expect(groupId).toMatch(/^mlg_/);
    expect(group).toEqual({ name: "Quality", color: "#16a34a" });
  });

  it("retains a recognized backend failure from the production save path", async () => {
    const backendError: ErrorResponse = {
      error_code: VALIDATION_ERROR_CODE.FIELD_INVALID,
      error_id: buildErrorId(),
      category: "validation",
      detail: "Rejected model label group definition.",
      workflow_error_policy: null,
      context: { field: "model_label_group_definitions" },
    };
    mockUpdatePreference.mockRejectedValue(backendError);

    render(
      <>
        <ModelLibraryLabelGroupsTab />
        <NotificationHistoryProbe />
      </>,
    );

    fireEvent.change(screen.getByPlaceholderText("Group name"), { target: { value: "Quality" } });
    fireEvent.click(screen.getByRole("button", { name: /Create group/ }));

    await waitFor(() =>
      expect(toast.error).toHaveBeenCalledWith(
        "Failed to save model library changes.",
        expect.objectContaining({ description: undefined }),
      ),
    );
    const history = screen.getByTestId("notification-history");
    expect(history).toHaveTextContent(VALIDATION_ERROR_CODE.FIELD_INVALID);
    expect(history).toHaveTextContent("This field is invalid");
    expect(history).toHaveTextContent("Rejected model label group definition.");
    expect(history).toHaveTextContent("model_label_group_definitions");
  });

  it("blocks duplicate label group creation", () => {
    render(<ModelLibraryLabelGroupsTab />);

    fireEvent.change(screen.getByPlaceholderText("Group name"), { target: { value: "speed" } });

    expect(screen.getByText("A label group with this name already exists.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Create group/ })).toBeDisabled();
  });

  it("blocks duplicate label group rename", () => {
    mockCatalogState = {
      ...mockCatalogState,
      viewModel: {
        ...defaultViewModel,
        labelGroupDefinitions: [
          { group_id: speedGroupId, name: "Speed", color: "#2563eb" },
          { group_id: qualityGroupId, name: "Quality", color: "#16a34a" },
        ],
      },
    };
    render(<ModelLibraryLabelGroupsTab />);

    fireEvent.change(screen.getByDisplayValue("Quality"), { target: { value: "speed" } });

    expect(screen.getAllByRole("button", { name: "Save" })[1]).toBeDisabled();
  });

  it("saves label group color changes", async () => {
    mockUpdatePreference.mockResolvedValue(undefined);
    mockRefreshCatalog.mockResolvedValue(undefined);
    render(<ModelLibraryLabelGroupsTab />);

    fireEvent.change(screen.getAllByLabelText("Group color")[1], { target: { value: "#dc2626" } });
    fireEvent.click(screen.getByRole("button", { name: "Save" }));

    await waitFor(() =>
      expect(mockUpdatePreference).toHaveBeenCalledWith({
        model_label_group_definitions: {
          [speedGroupId]: {
            name: "Speed",
            color: "#dc2626",
          },
        },
      }),
    );
  });

  it("deletes label groups through the generated group delete payload", async () => {
    mockUpdatePreference.mockResolvedValue(undefined);
    mockRefreshCatalog.mockResolvedValue(undefined);
    render(<ModelLibraryLabelGroupsTab />);

    fireEvent.click(screen.getByRole("button", { name: "Delete" }));
    expect(screen.getByRole("heading", { name: "Delete label group?" })).toBeInTheDocument();
    expect(screen.getByText(/Affected labels: 1/)).toBeInTheDocument();
    expect(requireHtmlElement(screen.getAllByRole("button", { name: "Delete" }).at(-1))).toHaveClass("bg-destructive");
    fireEvent.click(requireHtmlElement(screen.getAllByRole("button", { name: "Delete" }).at(-1)));

    await waitFor(() =>
      expect(mockUpdatePreference).toHaveBeenCalledWith({
        delete_model_label_group_ids: [speedGroupId],
      }),
    );
  });
});

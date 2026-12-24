import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { render } from "@/test/utils/test-utils";
import { requireHtmlElement, requireHtmlTableElement } from "@/test/utils/typed-test-fixtures";
import { trustedModelLabelGroupId, trustedModelLabelId, trustedProviderId } from "@/types/semantic-types.gen";
import type { ModelCatalogViewModel } from "../hooks/useModelCatalog";
import { createDefaultModelCatalogViewModel } from "./__tests__/ModelLibraryPage.testUtils";
import { ModelLibraryLabelsTab } from "./ModelLibraryPage";

const mockUpdatePreference = vi.fn();
const mockRefreshCatalog = vi.fn();

let mockCatalogState: {
  viewModel: ModelCatalogViewModel;
  isLoading: boolean;
  error: unknown;
  refreshCatalog: typeof mockRefreshCatalog;
};

vi.mock("@/hooks/usePageTitle", () => ({
  usePageTitle: vi.fn(),
}));

vi.mock("@/hooks/useUserSetting", () => ({
  useUserSetting: () => ({}),
}));

vi.mock("@/hooks/useSettingMutations", () => ({
  useSettingMutations: () => ({
    updateModelUserMetadata: mockUpdatePreference,
  }),
}));

vi.mock("emoji-picker-react", () => ({
  default: ({ onEmojiClick }: { onEmojiClick: (emojiData: { emoji: string }) => void }) => (
    <button type="button" onClick={() => onEmojiClick({ emoji: "🚀" })}>
      Pick rocket emoji
    </button>
  ),
  EmojiStyle: { NATIVE: "native" },
  Theme: { AUTO: "auto" },
}));

vi.mock("../hooks/useModelCatalog", () => ({
  useModelCatalog: () => mockCatalogState,
}));

const fastLabelId = trustedModelLabelId("ml_fast");
const reliableLabelId = trustedModelLabelId("ml_reliable");
const speedGroupId = trustedModelLabelGroupId("mlg_speed");
const qualityGroupId = trustedModelLabelGroupId("mlg_quality");
const brokenProviderId = trustedProviderId("broken");
const openaiProviderId = trustedProviderId("openai");

const defaultViewModel = createDefaultModelCatalogViewModel({
  fastLabelId,
  brokenProviderId,
  openaiProviderId,
  groupId: speedGroupId,
});

describe("ModelLibraryLabelsTab", () => {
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

  it("renders labels as a separate workspace", () => {
    render(<ModelLibraryLabelsTab />);

    expect(screen.getByRole("heading", { name: "Label Manager" })).toBeInTheDocument();
    expect(screen.getByRole("columnheader", { name: "Label" })).toBeInTheDocument();
    expect(screen.getAllByRole("columnheader", { name: "Group" }).length).toBeGreaterThan(0);
    expect(screen.getByRole("columnheader", { name: "Models" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Create label/ })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Merge" })).toBeInTheDocument();
    expect(screen.getByText("1 models")).toBeInTheDocument();
    expect(screen.getByText("Fast")).toBeInTheDocument();
    expect(screen.getAllByText("Speed").length).toBeGreaterThan(0);
  });

  it("groups the label list rows by label group and marks group boundaries", () => {
    mockCatalogState = {
      ...mockCatalogState,
      viewModel: {
        ...defaultViewModel,
        labelGroupDefinitions: [
          { group_id: speedGroupId, name: "Speed", color: "#2563eb" },
          { group_id: qualityGroupId, name: "Quality", color: "#16a34a" },
        ],
        labelDefinitions: [
          { label_id: reliableLabelId, name: "Reliable", icon: "R", group_id: qualityGroupId },
          { label_id: fastLabelId, name: "Fast", icon: "F", group_id: speedGroupId },
        ],
      },
    };
    render(<ModelLibraryLabelsTab />);

    const labelHeader = screen.getByRole("columnheader", { name: "Label" });
    const labelTable = requireHtmlTableElement(labelHeader.closest("table"));
    const rows = within(labelTable).getAllByRole("row").slice(1);
    expect(rows).toHaveLength(2);
    expect(rows[0].textContent).toContain("Fast");
    expect(rows[1].textContent).toContain("Reliable");
    expect(rows[1]).toHaveClass("border-t-2");
  });

  it("blocks duplicate label creation", () => {
    render(<ModelLibraryLabelsTab />);

    fireEvent.change(screen.getByPlaceholderText("New label name"), { target: { value: "fast" } });

    expect(screen.getByText("A label with this name already exists.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Create label/ })).toBeDisabled();
  });

  it("creates icon-only labels", async () => {
    mockUpdatePreference.mockResolvedValue(undefined);
    mockRefreshCatalog.mockResolvedValue(undefined);
    render(<ModelLibraryLabelsTab />);

    fireEvent.click(screen.getByRole("button", { name: "Use text input" }));
    fireEvent.change(screen.getByLabelText("New label icon"), { target: { value: "🚀" } });
    fireEvent.click(screen.getByRole("button", { name: /Create label/ }));

    await waitFor(() => expect(mockUpdatePreference).toHaveBeenCalledTimes(1));
    const body = mockUpdatePreference.mock.calls[0][0];
    const [labelId, label] = Object.entries(body.model_label_definitions)[0];
    expect(labelId).toMatch(/^ml_/);
    expect(label).toEqual({ name: "", group_id: null, icon: "🚀" });
  });

  it("creates labels with an emoji selected from the picker", async () => {
    mockUpdatePreference.mockResolvedValue(undefined);
    mockRefreshCatalog.mockResolvedValue(undefined);
    render(<ModelLibraryLabelsTab />);

    fireEvent.click(screen.getByRole("button", { name: "Icon picker" }));
    fireEvent.click(screen.getByRole("button", { name: "Pick rocket emoji" }));
    fireEvent.change(screen.getByPlaceholderText("New label name"), { target: { value: "Rocket" } });
    fireEvent.click(screen.getByRole("button", { name: /Create label/ }));

    await waitFor(() => expect(mockUpdatePreference).toHaveBeenCalledTimes(1));
    const body = mockUpdatePreference.mock.calls[0][0];
    const [, label] = Object.entries(body.model_label_definitions)[0];
    expect(label).toEqual({ name: "Rocket", group_id: null, icon: "🚀" });
  });

  it("edits one label at a time from a dialog", async () => {
    mockUpdatePreference.mockResolvedValue(undefined);
    mockRefreshCatalog.mockResolvedValue(undefined);
    render(<ModelLibraryLabelsTab />);

    fireEvent.click(screen.getAllByRole("button", { name: "Edit" })[0]);
    fireEvent.change(screen.getByDisplayValue("Fast"), { target: { value: "Fast lane" } });
    fireEvent.click(screen.getByRole("button", { name: "Icon picker" }));
    fireEvent.click(screen.getByRole("button", { name: "Pick rocket emoji" }));
    fireEvent.click(screen.getByRole("button", { name: "Save" }));

    await waitFor(() =>
      expect(mockUpdatePreference).toHaveBeenCalledWith({
        model_label_definitions: {
          [fastLabelId]: {
            name: "Fast lane",
            group_id: speedGroupId,
            icon: "🚀",
            description: null,
          },
        },
      }),
    );
  });

  it("keeps the label draft when the group list changes", async () => {
    const view = render(<ModelLibraryLabelsTab />);
    await userEvent.setup().click(screen.getAllByRole("button", { name: "Edit" })[0]);
    fireEvent.change(screen.getByDisplayValue("Fast"), { target: { value: "Edited" } });

    mockCatalogState = {
      ...mockCatalogState,
      viewModel: {
        ...mockCatalogState.viewModel,
        labelGroupDefinitions: [
          ...mockCatalogState.viewModel.labelGroupDefinitions,
          { group_id: qualityGroupId, name: "Quality", color: "#16a34a" },
        ],
      },
    };
    view.rerender(<ModelLibraryLabelsTab />);

    expect(screen.getByDisplayValue("Edited")).toBeInTheDocument();
  });

  it("allows existing labels to keep only an icon", async () => {
    mockUpdatePreference.mockResolvedValue(undefined);
    mockRefreshCatalog.mockResolvedValue(undefined);
    render(<ModelLibraryLabelsTab />);

    fireEvent.click(screen.getAllByRole("button", { name: "Edit" })[0]);
    fireEvent.change(screen.getByDisplayValue("Fast"), { target: { value: "" } });
    fireEvent.click(screen.getByRole("button", { name: "Icon picker" }));
    fireEvent.click(screen.getByRole("button", { name: "Pick rocket emoji" }));
    fireEvent.click(screen.getByRole("button", { name: "Save" }));

    await waitFor(() =>
      expect(mockUpdatePreference).toHaveBeenCalledWith({
        model_label_definitions: {
          [fastLabelId]: {
            name: "",
            group_id: speedGroupId,
            icon: "🚀",
            description: null,
          },
        },
      }),
    );
  });

  it("clears a selected icon with one click", async () => {
    mockUpdatePreference.mockResolvedValue(undefined);
    mockRefreshCatalog.mockResolvedValue(undefined);
    render(<ModelLibraryLabelsTab />);

    fireEvent.click(screen.getAllByRole("button", { name: "Edit" })[0]);
    fireEvent.click(screen.getByRole("button", { name: "Icon picker" }));
    fireEvent.click(screen.getByRole("button", { name: "Pick rocket emoji" }));
    fireEvent.click(screen.getByRole("button", { name: "Clear icon" }));
    fireEvent.click(screen.getByRole("button", { name: "Save" }));

    await waitFor(() =>
      expect(mockUpdatePreference).toHaveBeenCalledWith({
        model_label_definitions: {
          [fastLabelId]: {
            name: "Fast",
            group_id: speedGroupId,
            icon: null,
            description: null,
          },
        },
      }),
    );
  });

  it("switches to a text input for the icon when the keyboard button is clicked", () => {
    render(<ModelLibraryLabelsTab />);

    fireEvent.click(screen.getAllByRole("button", { name: "Edit" })[0]);

    expect(screen.getByRole("heading", { level: 3, name: "Label details" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 3, name: "Group" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Icon picker" })).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Use text input" }));

    expect(screen.getByRole("button", { name: "Icon picker" })).toBeInTheDocument();
    fireEvent.change(screen.getByRole("textbox", { name: "Icon" }), { target: { value: "F2" } });
    expect(screen.getByRole("textbox", { name: "Icon" })).toHaveValue("F2");
    fireEvent.click(screen.getByRole("button", { name: "Clear icon" }));
    expect(screen.getByRole("textbox", { name: "Icon" })).toHaveValue("");

    fireEvent.click(screen.getByRole("button", { name: "Icon picker" }));
    expect(screen.getByRole("button", { name: "Pick rocket emoji" })).toBeInTheDocument();
  });

  it("creates a new group inline from the edit label dialog and assigns it to the label", async () => {
    const user = userEvent.setup();
    mockUpdatePreference.mockResolvedValue(undefined);
    mockRefreshCatalog.mockResolvedValue(undefined);
    render(<ModelLibraryLabelsTab />);

    await user.click(screen.getAllByRole("button", { name: "Edit" })[0]);
    await user.click(screen.getByRole("combobox"));
    await user.click(screen.getByRole("option", { name: "(New Group)" }));
    await user.type(screen.getByPlaceholderText("New group name"), "Quality");
    await user.click(screen.getByRole("button", { name: "Save" }));

    await waitFor(() => expect(mockUpdatePreference).toHaveBeenCalledTimes(1));
    const body = mockUpdatePreference.mock.calls[0][0];
    const [newGroupId, groupUpdate] = Object.entries(body.model_label_group_definitions)[0];
    expect(newGroupId).toMatch(/^mlg_/);
    expect(groupUpdate).toEqual({ name: "Quality", color: "#16a34a" });
    expect(body.model_label_definitions[fastLabelId]).toEqual({
      name: "Fast",
      group_id: newGroupId,
      icon: "F",
      description: null,
    });
  });

  it("lets the user pick a custom color for the inline new group", async () => {
    const user = userEvent.setup();
    mockUpdatePreference.mockResolvedValue(undefined);
    mockRefreshCatalog.mockResolvedValue(undefined);
    render(<ModelLibraryLabelsTab />);

    await user.click(screen.getAllByRole("button", { name: "Edit" })[0]);
    await user.click(screen.getByRole("combobox"));
    await user.click(screen.getByRole("option", { name: "(New Group)" }));
    await user.type(screen.getByPlaceholderText("New group name"), "Quality");
    fireEvent.change(screen.getByLabelText("Group color"), { target: { value: "#dc2626" } });
    await user.click(screen.getByRole("button", { name: "Save" }));

    await waitFor(() => expect(mockUpdatePreference).toHaveBeenCalledTimes(1));
    const body = mockUpdatePreference.mock.calls[0][0];
    const [, groupUpdate] = Object.entries(body.model_label_group_definitions)[0];
    expect(groupUpdate).toEqual({ name: "Quality", color: "#dc2626" });
  });

  it("blocks saving when the inline new group name duplicates an existing group", async () => {
    const user = userEvent.setup();
    render(<ModelLibraryLabelsTab />);

    await user.click(screen.getAllByRole("button", { name: "Edit" })[0]);
    await user.click(screen.getByRole("combobox"));
    await user.click(screen.getByRole("option", { name: "(New Group)" }));
    await user.type(screen.getByPlaceholderText("New group name"), "speed");

    expect(screen.getByText("A label group with this name already exists.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Save" })).toBeDisabled();
  });

  it("shows affected model count and samples before deleting a label", () => {
    render(<ModelLibraryLabelsTab />);

    fireEvent.click(screen.getAllByRole("button", { name: "Delete" })[0]);

    expect(screen.getByRole("heading", { name: "Delete label?" })).toBeInTheDocument();
    expect(screen.getByText(/daily/)).toBeInTheDocument();
    expect(screen.getByText(/clears it from/)).toBeInTheDocument();
    expect(requireHtmlElement(screen.getAllByRole("button", { name: "Delete" }).at(-1))).toHaveClass("bg-destructive");
  });

  it("shows affected model count before merging labels and sends merge payload", async () => {
    const user = userEvent.setup();
    mockUpdatePreference.mockResolvedValue(undefined);
    mockRefreshCatalog.mockResolvedValue(undefined);
    mockCatalogState = {
      ...mockCatalogState,
      viewModel: {
        ...defaultViewModel,
        labelDefinitions: [
          { label_id: fastLabelId, name: "Fast", icon: "F", group_id: speedGroupId },
          { label_id: reliableLabelId, name: "Reliable", icon: "R", group_id: speedGroupId },
        ],
      },
    };
    render(<ModelLibraryLabelsTab />);

    const comboBoxes = screen.getAllByRole("combobox");
    await user.click(comboBoxes[1]);
    await user.click(screen.getByRole("option", { name: "Fast" }));
    await user.click(comboBoxes[2]);
    await user.click(screen.getByRole("option", { name: "Reliable" }));
    await user.click(screen.getByRole("button", { name: "Merge" }));

    expect(screen.getByRole("heading", { name: "Merge labels?" })).toBeInTheDocument();
    expect(screen.getByText(/daily/)).toBeInTheDocument();
    expect(screen.getByText(/will move to the target label/)).toBeInTheDocument();
    expect(requireHtmlElement(screen.getAllByRole("button", { name: "Merge" }).at(-1))).toHaveClass("bg-primary");
    await user.click(requireHtmlElement(screen.getAllByRole("button", { name: "Merge" }).at(-1)));

    await waitFor(() =>
      expect(mockUpdatePreference).toHaveBeenCalledWith({
        merge_model_labels: [{ source_label_ids: [fastLabelId], target_label_id: reliableLabelId }],
      }),
    );
  });
});

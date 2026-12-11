import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { WorkflowManagerToolbar } from "./WorkflowManagerToolbar";

vi.mock("react-i18next", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-i18next")>()),
  useTranslation: () => ({
    t: (key: string) => key,
  }),
}));

const buildProps = (overrides: Partial<Parameters<typeof WorkflowManagerToolbar>[0]> = {}) => ({
  isEditable: true,
  onExport: vi.fn(),
  onImport: vi.fn<(content: string) => Promise<void>>().mockResolvedValue(undefined),
  onNew: vi.fn(),
  onOpenPresets: vi.fn(),
  ...overrides,
});

const getFileInput = (): HTMLInputElement => {
  const input = document.querySelector<HTMLInputElement>('input[type="file"]');
  if (!input) throw new Error("workflow file input not found");
  return input;
};

describe("WorkflowManagerToolbar", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("calls onExport when the export button is clicked", async () => {
    const user = userEvent.setup();
    const props = buildProps();
    render(<WorkflowManagerToolbar {...props} />);

    await user.click(screen.getByRole("button", { name: "chat.parameters.workflows.moreActions" }));
    await user.click(screen.getByRole("menuitem", { name: "chat.parameters.workflows.dialog.exportWorkflow" }));

    expect(props.onExport).toHaveBeenCalledOnce();
  });

  it("calls onNew when the new button is clicked", async () => {
    const user = userEvent.setup();
    const props = buildProps();
    render(<WorkflowManagerToolbar {...props} />);

    await user.click(screen.getByRole("button", { name: "chat.parameters.workflows.new" }));

    expect(props.onNew).toHaveBeenCalledOnce();
  });

  it("shows the presets action directly and calls onOpenPresets when clicked", async () => {
    const user = userEvent.setup();
    const props = buildProps();
    render(<WorkflowManagerToolbar {...props} />);

    const presetsButton = screen.getByRole("button", { name: "chat.parameters.workflows.presets.button" });
    expect(presetsButton).toBeInTheDocument();
    await user.click(presetsButton);

    expect(props.onOpenPresets).toHaveBeenCalledOnce();
  });

  it("disables all buttons when isEditable is false", () => {
    render(<WorkflowManagerToolbar {...buildProps({ isEditable: false })} />);

    const buttons = screen.getAllByRole("button");
    for (const btn of buttons) {
      expect(btn).toBeDisabled();
    }
  });

  it("opens file input when import button is clicked", async () => {
    const user = userEvent.setup();
    render(<WorkflowManagerToolbar {...buildProps()} />);

    const input = getFileInput();
    const click = vi.spyOn(input, "click").mockImplementation(() => {});

    await user.click(screen.getByRole("button", { name: "chat.parameters.workflows.moreActions" }));
    await user.click(screen.getByRole("menuitem", { name: "chat.parameters.workflows.dialog.importWorkflow" }));

    expect(click).toHaveBeenCalledOnce();
  });

  it("keeps secondary actions behind an explicit touch-sized menu trigger", () => {
    render(<WorkflowManagerToolbar {...buildProps()} />);

    expect(screen.getByRole("button", { name: "chat.parameters.workflows.moreActions" })).toHaveClass(
      "touch-target",
      "size-11",
    );
    expect(screen.getByRole("button", { name: "chat.parameters.workflows.new" })).toHaveClass(
      "touch-target",
      "size-11",
    );
    expect(
      screen.queryByRole("menuitem", { name: "chat.parameters.workflows.dialog.exportWorkflow" }),
    ).not.toBeInTheDocument();
  });

  it("calls onImport with file content when a JSON file is selected", async () => {
    const user = userEvent.setup();
    const props = buildProps();
    render(<WorkflowManagerToolbar {...props} />);

    const file = new File(['[{"id":"abc"}]'], "workflows.json", { type: "application/json" });
    const input = getFileInput();
    await user.upload(input, file);

    await vi.waitFor(() => {
      expect(props.onImport).toHaveBeenCalledWith('[{"id":"abc"}]');
    });
  });

  it("does nothing when file input change fires with no file selected", async () => {
    const props = buildProps();
    render(<WorkflowManagerToolbar {...props} />);

    // Trigger change event with empty files list
    const input = getFileInput();
    input.dispatchEvent(new Event("change", { bubbles: true }));

    expect(props.onImport).not.toHaveBeenCalled();
  });

  it("does not call onImport when FileReader result is not a string", async () => {
    const user = userEvent.setup();
    const props = buildProps();
    render(<WorkflowManagerToolbar {...props} />);

    // Patch FileReader to return a non-string result
    const OriginalFileReader = globalThis.FileReader;
    class FakeFileReader extends OriginalFileReader {
      readAsText(_blob: Blob): void {
        setTimeout(() => {
          Object.defineProperty(this, "result", { value: null });
          this.dispatchEvent(new ProgressEvent("load", {}));
        }, 0);
      }
    }
    vi.stubGlobal("FileReader", FakeFileReader);

    const file = new File(["data"], "workflows.json", { type: "application/json" });
    const input = getFileInput();
    await user.upload(input, file);

    await new Promise((r) => setTimeout(r, 50));

    expect(props.onImport).not.toHaveBeenCalled();

    globalThis.FileReader = OriginalFileReader;
  });
});

import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { ExportDropdown } from "./ExportDropdown";

vi.mock("react-i18next", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-i18next")>()),
  useTranslation: () => ({ t: (key: string) => key }),
}));

describe("ExportDropdown", () => {
  it("exports and changes format from the menu", async () => {
    const user = userEvent.setup();
    const onExport = vi.fn();
    const onFormatChange = vi.fn();
    render(
      <ExportDropdown
        exportFormat="json"
        exportScope="full_tree"
        onExport={onExport}
        onFormatChange={onFormatChange}
        onScopeChange={vi.fn()}
        includeMedia={false}
        onIncludeMediaChange={vi.fn()}
      />,
    );

    await user.click(screen.getByTitle("chat.actions.export"));
    expect(onExport).toHaveBeenCalledOnce();

    await user.click(screen.getByTitle("chat.actions.changeExportFormat"));
    await user.click(await screen.findByText("TOML"));
    expect(onFormatChange).toHaveBeenCalledWith("toml");
  });

  it("toggles full tree export scope from the menu", async () => {
    const user = userEvent.setup();
    const onScopeChange = vi.fn();
    render(
      <ExportDropdown
        exportFormat="json"
        exportScope="full_tree"
        onExport={vi.fn()}
        onFormatChange={vi.fn()}
        onScopeChange={onScopeChange}
        includeMedia={false}
        onIncludeMediaChange={vi.fn()}
      />,
    );

    await user.click(screen.getByTitle("chat.actions.changeExportFormat"));
    const fullTreeSwitch = await screen.findByRole("switch", { name: "chat.actions.exportScopeFullTree" });
    expect(fullTreeSwitch).toBeChecked();

    await user.click(screen.getByText("chat.actions.exportScopeFullTree"));

    expect(onScopeChange).toHaveBeenCalledWith("active_path");
  });

  it("enables full tree export when the scope switch is off", async () => {
    const user = userEvent.setup();
    const onScopeChange = vi.fn();
    render(
      <ExportDropdown
        exportFormat="json"
        exportScope="active_path"
        onExport={vi.fn()}
        onFormatChange={vi.fn()}
        onScopeChange={onScopeChange}
        includeMedia={false}
        onIncludeMediaChange={vi.fn()}
      />,
    );

    await user.click(screen.getByTitle("chat.actions.changeExportFormat"));
    const fullTreeSwitch = await screen.findByRole("switch", { name: "chat.actions.exportScopeFullTree" });
    expect(fullTreeSwitch).not.toBeChecked();

    await user.click(fullTreeSwitch);

    expect(onScopeChange).toHaveBeenCalledWith("full_tree");
  });

  it("selects the export format with radio buttons", async () => {
    const user = userEvent.setup();
    const onFormatChange = vi.fn();
    render(
      <ExportDropdown
        exportFormat="json"
        exportScope="full_tree"
        onExport={vi.fn()}
        onFormatChange={onFormatChange}
        onScopeChange={vi.fn()}
        includeMedia={false}
        onIncludeMediaChange={vi.fn()}
      />,
    );

    await user.click(screen.getByTitle("chat.actions.changeExportFormat"));
    expect(screen.getByRole("radio", { name: "JSON" })).toBeChecked();
    expect(screen.getByRole("radio", { name: "TOML" })).not.toBeChecked();

    await user.click(screen.getByRole("radio", { name: "TOML" }));

    expect(onFormatChange).toHaveBeenCalledWith("toml");
  });

  it("toggles include-media from the menu", async () => {
    const user = userEvent.setup();
    const onIncludeMediaChange = vi.fn();
    render(
      <ExportDropdown
        exportFormat="json"
        exportScope="full_tree"
        onExport={vi.fn()}
        onFormatChange={vi.fn()}
        onScopeChange={vi.fn()}
        includeMedia={false}
        onIncludeMediaChange={onIncludeMediaChange}
      />,
    );

    await user.click(screen.getByTitle("chat.actions.changeExportFormat"));
    const includeMediaSwitch = await screen.findByRole("switch", { name: "chat.actions.exportIncludeMedia" });
    expect(includeMediaSwitch).not.toBeChecked();

    await user.click(includeMediaSwitch);

    expect(onIncludeMediaChange).toHaveBeenCalledWith(true);
  });

  it("disables export controls", () => {
    render(
      <ExportDropdown
        exportFormat="toml"
        exportScope="full_tree"
        onExport={vi.fn()}
        onFormatChange={vi.fn()}
        onScopeChange={vi.fn()}
        includeMedia={false}
        onIncludeMediaChange={vi.fn()}
        disabled
      />,
    );

    expect(screen.getByTitle("chat.actions.export")).toBeDisabled();
    expect(screen.getByTitle("chat.actions.changeExportFormat")).toBeDisabled();
  });

  it("shows the preparing state while exporting", () => {
    render(
      <ExportDropdown
        exportFormat="json"
        exportScope="full_tree"
        onExport={vi.fn()}
        onFormatChange={vi.fn()}
        onScopeChange={vi.fn()}
        includeMedia={false}
        onIncludeMediaChange={vi.fn()}
        isExporting
      />,
    );

    expect(screen.getByRole("status")).toHaveTextContent("chat.actions.preparingExport");
    expect(screen.getByRole("button", { name: "chat.actions.preparingExport" })).toBeDisabled();
  });
});

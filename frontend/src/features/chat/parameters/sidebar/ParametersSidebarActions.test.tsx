import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { ParametersSidebarActions } from "./ParametersSidebarActions";

vi.mock("react-i18next", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-i18next")>()),
  useTranslation: () => ({
    t: (key: string) => key,
  }),
}));

describe("ParametersSidebarActions", () => {
  it("shows unpin and collapse actions when pinned", async () => {
    const user = userEvent.setup();
    const onPinToggle = vi.fn();
    const onCollapse = vi.fn();

    render(<ParametersSidebarActions isPinned={true} onPinToggle={onPinToggle} onCollapse={onCollapse} />);

    const unpinButton = screen.getByRole("button", { name: "chat.actions.unpinToolsPanel" });
    expect(unpinButton).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByTestId("chat-parameters-pinned-icon")).toHaveAttribute("fill", "currentColor");

    await user.click(unpinButton);
    await user.click(screen.getByRole("button", { name: "chat.actions.collapseToolsPanel" }));

    expect(onPinToggle).toHaveBeenCalledOnce();
    expect(onCollapse).toHaveBeenCalledOnce();
  });

  it("shows pin and collapse actions when unpinned", async () => {
    const user = userEvent.setup();
    const onPinToggle = vi.fn();
    const onCollapse = vi.fn();

    render(<ParametersSidebarActions isPinned={false} onPinToggle={onPinToggle} onCollapse={onCollapse} />);

    const pinButton = screen.getByRole("button", { name: "chat.actions.pinToolsPanel" });
    expect(pinButton).toHaveAttribute("aria-pressed", "false");
    expect(screen.getByTestId("chat-parameters-unpinned-icon")).toHaveAttribute("fill", "none");

    await user.click(screen.getByRole("button", { name: "chat.actions.collapseToolsPanel" }));

    expect(onCollapse).toHaveBeenCalledOnce();
  });
});

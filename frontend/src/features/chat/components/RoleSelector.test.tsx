import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { RoleSelector } from "./RoleSelector";

vi.mock("react-i18next", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-i18next")>()),
  useTranslation: () => ({ t: (key: string) => key }),
}));

describe("RoleSelector", () => {
  it("shows all roles and reports selection", async () => {
    const user = userEvent.setup();
    const onRoleChange = vi.fn();
    render(<RoleSelector selectedRole="user" onRoleChange={onRoleChange} />);

    await user.click(screen.getByTitle("chat.roles.user"));
    await user.click(await screen.findByText("chat.roles.assistant"));

    expect(onRoleChange).toHaveBeenCalledWith("assistant");
  });

  it("disables the trigger", () => {
    render(<RoleSelector selectedRole="system" onRoleChange={vi.fn()} disabled />);

    expect(screen.getByTitle("chat.roles.system")).toBeDisabled();
  });
});

import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ComponentProps } from "react";
import { MemoryRouter } from "react-router";
import { describe, expect, it, vi } from "vitest";
import type { NavigationInteraction, NavigationItem } from "@/types/navigation";
import { NavigationItemRenderer } from "./NavigationItem";

const icon = () => <span data-testid="icon" />;

const renderItem = (props: Partial<ComponentProps<typeof NavigationItemRenderer>> = {}) => {
  const defaultItem: NavigationItem = {
    label: "Chat",
    icon,
    href: "/chat",
  };

  const defaultProps = {
    item: defaultItem,
    isActive: () => false,
    collapsed: false,
  };

  return render(
    <MemoryRouter>
      <NavigationItemRenderer {...defaultProps} {...props} />
    </MemoryRouter>,
  );
};

describe("NavigationItemRenderer", () => {
  it("renders link items and applies active styling", () => {
    renderItem({ isActive: () => true });

    const link = screen.getByRole("link", { name: "Chat" });
    expect(link).toBeInTheDocument();
    expect(link.className).toContain("bg-primary");
    expect(link).toHaveAttribute("aria-current", "page");
  });

  it("renders trailing action to the right of the navigation item", () => {
    renderItem({
      item: {
        label: "Temporary Chat",
        icon,
        href: "/chat?temp=true",
        trailingAction: <button type="button">save</button>,
      },
    });

    expect(screen.getByRole("link", { name: "Temporary Chat" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "save" })).toBeInTheDocument();
  });

  it("renders href action items as links and still calls handlers", async () => {
    const user = userEvent.setup();
    const onClick = vi.fn((interaction: NavigationInteraction) => interaction.preventDefault());
    const onNavigate = vi.fn();

    renderItem({
      item: {
        label: "Execution",
        icon,
        href: "/chat#execution",
        onClick,
      },
      onNavigate,
    });

    await user.click(screen.getByRole("link", { name: "Execution" }));

    expect(onClick).toHaveBeenCalledTimes(1);
    expect(onNavigate).toHaveBeenCalledTimes(1);
  });

  it("calls action items without href and triggers onNavigate", async () => {
    const user = userEvent.setup();
    const onClick = vi.fn();
    const onNavigate = vi.fn();

    renderItem({
      item: {
        label: "Workflows",
        icon,
        onClick,
      },
      onNavigate,
    });

    await user.click(screen.getByRole("button", { name: "Workflows" }));

    expect(onClick).toHaveBeenCalledTimes(1);
    expect(onNavigate).toHaveBeenCalledTimes(1);
  });

  it("supports keyboard activation for action items", async () => {
    const user = userEvent.setup();
    const onClick = vi.fn();
    const onNavigate = vi.fn();

    renderItem({
      item: {
        label: "Log",
        icon,
        onClick,
      },
      onNavigate,
    });

    const button = screen.getByRole("button", { name: "Log" });
    button.focus();
    await user.keyboard("{Enter}");

    expect(onClick).toHaveBeenCalledTimes(1);
    expect(onNavigate).toHaveBeenCalledTimes(1);
  });

  it("does not render trailing action when collapsed", () => {
    renderItem({
      collapsed: true,
      item: {
        label: "Temporary Chat",
        icon,
        href: "/chat?temp=true",
        trailingAction: <button type="button">save</button>,
      },
    });

    expect(screen.queryByRole("button", { name: "save" })).not.toBeInTheDocument();
  });
});

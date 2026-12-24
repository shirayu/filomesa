import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "./tabs";

function renderTabs(defaultValue = "first") {
  return render(
    <Tabs defaultValue={defaultValue}>
      <TabsList aria-label="Example sections">
        <TabsTrigger value="first">First section</TabsTrigger>
        <TabsTrigger value="second">Second section</TabsTrigger>
        <TabsTrigger value="third">Third section</TabsTrigger>
      </TabsList>
      <TabsContent value="first">First content</TabsContent>
      <TabsContent value="second">Second content</TabsContent>
      <TabsContent value="third">Third content</TabsContent>
    </Tabs>,
  );
}

describe("Tabs", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("keeps the tab list on one horizontally scrollable row", () => {
    renderTabs();

    expect(screen.getByRole("tablist")).toHaveClass("max-w-full", "flex-nowrap", "overflow-x-auto");
    expect(screen.getByRole("tablist")).not.toHaveClass("flex-wrap");
  });

  it("reveals the selected tab by scrolling only the list, never its ancestors", async () => {
    const scrollIntoView = vi.spyOn(HTMLElement.prototype, "scrollIntoView");
    // A 100px wide list whose third tab spans 160px-240px, outside the visible area.
    vi.spyOn(HTMLElement.prototype, "getBoundingClientRect").mockImplementation(function (this: HTMLElement) {
      return this.textContent === "Third section" ? new DOMRect(160, 0, 80, 20) : new DOMRect(0, 0, 100, 20);
    });
    renderTabs("third");

    await waitFor(() => expect(screen.getByRole("tablist").scrollLeft).toBe(140));
    expect(scrollIntoView).not.toHaveBeenCalled();
  });

  it("keeps keyboard focus and selection connected while moving across tabs", async () => {
    const user = userEvent.setup();
    const scrollIntoView = vi.spyOn(HTMLElement.prototype, "scrollIntoView");
    renderTabs();
    scrollIntoView.mockClear();

    await user.click(screen.getByRole("tab", { name: "First section" }));
    await user.keyboard("{ArrowRight}");

    const secondTab = screen.getByRole("tab", { name: "Second section" });
    expect(secondTab).toHaveFocus();
    expect(secondTab).toHaveAttribute("data-state", "active");
    expect(scrollIntoView).toHaveBeenCalledWith({ block: "nearest", inline: "nearest" });
  });

  it("keeps Home and End navigation connected to selection", async () => {
    const user = userEvent.setup();
    renderTabs();

    await user.click(screen.getByRole("tab", { name: "First section" }));
    await user.keyboard("{End}");

    const thirdTab = screen.getByRole("tab", { name: "Third section" });
    expect(thirdTab).toHaveFocus();
    expect(thirdTab).toHaveAttribute("data-state", "active");

    await user.keyboard("{Home}");

    const firstTab = screen.getByRole("tab", { name: "First section" });
    expect(firstTab).toHaveFocus();
    expect(firstTab).toHaveAttribute("data-state", "active");
  });
});

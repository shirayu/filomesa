import { fireEvent, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { ParameterRegistrant, renderMainLayout, setMatchMedia } from "./MainLayout.testUtils";

describe("MainLayout mobile parameters entry", () => {
  it("opens the workflows panel from the top mobile header on chat pages", () => {
    setMatchMedia(false);
    const onOpen = vi.fn();
    renderMainLayout({ initialEntries: ["/chat"], children: <ParameterRegistrant onOpen={onOpen} /> });

    fireEvent.click(screen.getByTestId("mobile-parameters-open-trigger"));

    expect(onOpen).toHaveBeenCalledTimes(1);
    expect(onOpen).toHaveBeenCalledWith("workflows");
  });

  it("does not show the parameters entry on non-chat pages", () => {
    setMatchMedia(false);
    renderMainLayout({ initialEntries: ["/settings"] });

    expect(screen.queryByTestId("mobile-parameters-open-trigger")).toBeNull();
  });
});

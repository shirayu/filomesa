import { act, render } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { ViewportContractProvider } from "./ViewportContractProvider";

afterEach(() => {
  document.documentElement.style.removeProperty("--app-viewport-height");
});

describe("ViewportContractProvider", () => {
  it("synchronizes the app viewport token with the current browser height", () => {
    render(
      <ViewportContractProvider>
        <div />
      </ViewportContractProvider>,
    );

    expect(document.documentElement.style.getPropertyValue("--app-viewport-height")).toBe(`${window.innerHeight}px`);
    expect(document.documentElement.style.getPropertyValue("--modal-viewport-height")).toBe(`${window.innerHeight}px`);
  });

  it("updates the token when the browser viewport is resized", () => {
    render(<ViewportContractProvider>content</ViewportContractProvider>);
    Object.defineProperty(window, "innerHeight", { configurable: true, value: 500 });

    act(() => {
      window.dispatchEvent(new Event("resize"));
    });

    expect(document.documentElement.style.getPropertyValue("--app-viewport-height")).toBe("500px");
    expect(document.documentElement.style.getPropertyValue("--modal-viewport-height")).toBe("500px");
  });

  it("updates the token when focus can change the visual viewport", () => {
    render(<ViewportContractProvider>content</ViewportContractProvider>);
    Object.defineProperty(window, "innerHeight", { configurable: true, value: 500 });

    act(() => {
      window.dispatchEvent(new Event("focusin"));
    });

    expect(document.documentElement.style.getPropertyValue("--app-viewport-height")).toBe("500px");
    expect(document.documentElement.style.getPropertyValue("--modal-viewport-height")).toBe("500px");
  });
});

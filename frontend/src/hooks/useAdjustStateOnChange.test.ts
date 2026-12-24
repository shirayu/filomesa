import { renderHook } from "@testing-library/react";
import { useState } from "react";
import { describe, expect, it } from "vitest";
import { useAdjustStateOnChange } from "./useAdjustStateOnChange";

describe("useAdjustStateOnChange", () => {
  it("leaves the initial state alone and adjusts it in the render where the value changes", () => {
    const rendered: string[] = [];
    const { rerender } = renderHook(
      (value: string) => {
        const [state, setState] = useState("initial");
        useAdjustStateOnChange(value, (previous) => setState(`${previous}->${value}`));
        rendered.push(state);
      },
      { initialProps: "a" },
    );

    rerender("a");
    rerender("b");

    expect(rendered).toEqual(["initial", "initial", "initial", "a->b"]);
  });
});

import { render } from "@testing-library/react";
import { type RefObject, useLayoutEffect } from "react";
import { describe, expect, it } from "vitest";
import { useLatestRef } from "./useLatestRef";

const Child = ({ latest, seen }: { latest: RefObject<string>; seen: string[] }) => {
  useLayoutEffect(() => {
    seen.push(latest.current);
  });
  return null;
};

const Parent = ({ value, seen }: { value: string; seen: string[] }) => (
  <Child latest={useLatestRef(value)} seen={seen} />
);

describe("useLatestRef", () => {
  it("shows the committed value to a child's layout effect", () => {
    const seen: string[] = [];
    const { rerender } = render(<Parent value="first" seen={seen} />);

    rerender(<Parent value="second" seen={seen} />);

    expect(seen).toEqual(["first", "second"]);
  });
});

import { describe, expect, it } from "vitest";
import { createNavigationInteraction } from "./events";

describe("navigation interaction fixtures", () => {
  it("preserves the navigation callback contract", () => {
    let prevented = false;
    const interaction = createNavigationInteraction(() => {
      prevented = true;
    });

    interaction.preventDefault();

    expect(prevented).toBe(true);
  });
});

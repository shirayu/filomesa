import { screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { render } from "@/test/utils/test-utils";
import { trustedProviderId } from "@/types/semantic-types.gen";
import { ProviderRuntimeStatusCell } from "./ProviderRuntimeStatusCell";

describe("ProviderRuntimeStatusCell", () => {
  const llamaSwapProviderId = trustedProviderId("llama-swap");

  it("links to the provider info page", () => {
    render(<ProviderRuntimeStatusCell providerId={llamaSwapProviderId} />);

    const link = screen.getByRole("link", { name: "Open provider info" });
    expect(link).toHaveAttribute("href", "/providers/llama-swap");
    expect(link).not.toHaveAttribute("target");
  });
});

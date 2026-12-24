import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { describe, expect, it } from "vitest";
import { gibToBytes, type ModelSizeRange } from "@/utils/modelSelectorStorage";
import { ModelSizeRangeFilter } from "./ModelSizeRangeFilter";

const t = (key: string) => key;
const MIN_LABEL = "chat.models.sizeMinThumb";
const MAX_LABEL = "chat.models.sizeMaxThumb";

const StatefulParent = () => {
  const [sizeRange, setSizeRange] = useState<ModelSizeRange>({ minBytes: gibToBytes(0), maxBytes: gibToBytes(64) });
  return (
    <>
      <ModelSizeRangeFilter
        sizeRange={sizeRange}
        includeUnknownSize
        onSizeRangeChange={setSizeRange}
        onIncludeUnknownSizeChange={() => {}}
        t={t}
      />
      <button type="button" onClick={() => setSizeRange({ minBytes: gibToBytes(8), maxBytes: gibToBytes(32) })}>
        replace range
      </button>
      <output>{`${sizeRange.minBytes}-${sizeRange.maxBytes}`}</output>
    </>
  );
};

describe("ModelSizeRangeFilter", () => {
  it("moves focus to the maximum input when Tab commits a changed minimum", async () => {
    const user = userEvent.setup();
    render(<StatefulParent />);
    const minInput = screen.getByRole("spinbutton", { name: MIN_LABEL });
    const maxInput = screen.getByRole("spinbutton", { name: MAX_LABEL });

    await user.clear(minInput);
    await user.type(minInput, "4");
    await user.tab();

    expect(screen.getByRole("status")).toHaveTextContent("4294967296-68719476736");
    expect(screen.getByRole("spinbutton", { name: MIN_LABEL })).toBe(minInput);
    expect(maxInput).toHaveFocus();
  });

  it("keeps slider thumb focus across consecutive arrow key commits", async () => {
    const user = userEvent.setup();
    render(<StatefulParent />);
    const minThumb = screen.getByRole("slider", { name: MIN_LABEL });

    minThumb.focus();
    await user.keyboard("{ArrowRight}");
    expect(minThumb).toHaveFocus();
    await user.keyboard("{ArrowRight}");

    expect(minThumb).toHaveFocus();
    expect(minThumb).toHaveAttribute("aria-valuenow", "2");
    expect(screen.getByRole("status")).toHaveTextContent("2147483648-68719476736");
  });

  it("shows a range replaced from outside in the inputs and slider", async () => {
    const user = userEvent.setup();
    render(<StatefulParent />);

    await user.click(screen.getByRole("button", { name: "replace range" }));

    expect(screen.getByRole("spinbutton", { name: MIN_LABEL })).toHaveValue(8);
    expect(screen.getByRole("spinbutton", { name: MAX_LABEL })).toHaveValue(32);
    expect(screen.getByRole("slider", { name: MIN_LABEL })).toHaveAttribute("aria-valuenow", "8");
    expect(screen.getByRole("slider", { name: MAX_LABEL })).toHaveAttribute("aria-valuenow", "32");
  });
});

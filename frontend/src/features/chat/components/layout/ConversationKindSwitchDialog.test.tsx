import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { trustedWireModelId } from "@/types/semantic-types.gen";
import { ConversationKindSwitchDialog } from "./ConversationKindSwitchDialog";

const t = (key: string) => key;
const pending = { modelId: trustedWireModelId("llama/decider"), targetKind: "decision" } as const;

describe("ConversationKindSwitchDialog", () => {
  it("renders nothing while no switch waits", () => {
    render(
      <ConversationKindSwitchDialog kindSwitch={{ pending: null, onConfirm: vi.fn(), onCancel: vi.fn() }} t={t} />,
    );

    expect(screen.queryByRole("alertdialog")).not.toBeInTheDocument();
  });

  it("confirms into a new conversation and cancels without side effects", async () => {
    const onConfirm = vi.fn();
    const onCancel = vi.fn();
    const user = userEvent.setup();
    render(<ConversationKindSwitchDialog kindSwitch={{ pending, onConfirm, onCancel }} t={t} />);

    expect(screen.getByText("chat.models.kindSwitch.toDecision")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "chat.models.kindSwitch.cancel" }));
    expect(onCancel).toHaveBeenCalledTimes(1);
    expect(onConfirm).not.toHaveBeenCalled();
  });

  it("calls confirm from the primary action", async () => {
    const onConfirm = vi.fn();
    render(<ConversationKindSwitchDialog kindSwitch={{ pending, onConfirm, onCancel: vi.fn() }} t={t} />);

    await userEvent.setup().click(screen.getByRole("button", { name: "chat.models.kindSwitch.confirm" }));

    expect(onConfirm).toHaveBeenCalledTimes(1);
  });
});

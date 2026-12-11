import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { MediaStatusBadge } from "@/features/media/components/MediaStatusBadge";

vi.mock("react-i18next", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-i18next")>()),
  useTranslation: () => ({
    t: (key: string) => key,
  }),
}));

describe("MediaStatusBadge", () => {
  it.each(["temporary", "in_use", "unreferenced"] as const)("renders the %s status with an icon", (status) => {
    const { container } = render(<MediaStatusBadge status={status} />);

    expect(screen.getByText(`media.status.${status}`)).toBeInTheDocument();
    expect(container.querySelector("svg")).toBeInTheDocument();
  });

  it("renders a plain (non-interactive) badge when there is no reference callback", () => {
    render(<MediaStatusBadge status="in_use" referencedSessionCount={2} />);

    expect(screen.queryByRole("button")).not.toBeInTheDocument();
  });

  it("renders a clickable badge that calls onViewReferences when in_use with references", async () => {
    const user = userEvent.setup();
    const onViewReferences = vi.fn();
    render(<MediaStatusBadge status="in_use" referencedSessionCount={2} onViewReferences={onViewReferences} />);

    const badge = screen.getByRole("button");
    expect(badge).toHaveClass("touch-target", "min-h-11");
    await user.click(badge);

    expect(onViewReferences).toHaveBeenCalled();
  });
});

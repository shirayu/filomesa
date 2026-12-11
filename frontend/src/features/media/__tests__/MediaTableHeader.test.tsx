import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { Table, TableBody } from "@/components/ui/table";
import { MediaTableHeader } from "@/features/media/components/MediaTableHeader";
import type { MediaSortOrder } from "@/types/api/types.gen";

vi.mock("react-i18next", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-i18next")>()),
  useTranslation: () => ({
    t: (key: string) => key,
  }),
}));

function renderHeader(
  overrides: {
    sort?: MediaSortOrder;
    onSortChange?: (sort: MediaSortOrder) => void;
    onStatusChange?: (status: string | null) => void;
    onPurposeChange?: (purpose: string | null) => void;
  } = {},
) {
  return render(
    <Table>
      <MediaTableHeader
        sort={overrides.sort ?? "created_desc"}
        onSortChange={overrides.onSortChange ?? vi.fn()}
        status={null}
        onStatusChange={overrides.onStatusChange ?? vi.fn()}
        purpose={null}
        onPurposeChange={overrides.onPurposeChange ?? vi.fn()}
      />
      <TableBody />
    </Table>,
  );
}

describe("MediaTableHeader", () => {
  it("sorts by name when the name header is clicked", async () => {
    const user = userEvent.setup();
    const onSortChange = vi.fn();
    renderHeader({ onSortChange });

    await user.click(screen.getByRole("button", { name: "media.columns.name" }));

    expect(onSortChange).toHaveBeenCalledWith("name_asc");
  });

  it("sorts by size when the size header is clicked", async () => {
    const user = userEvent.setup();
    const onSortChange = vi.fn();
    renderHeader({ onSortChange });

    await user.click(screen.getByRole("button", { name: "media.columns.size" }));

    expect(onSortChange).toHaveBeenCalledWith("size_desc");
  });

  it("toggles the modified sort direction on repeated clicks", async () => {
    const user = userEvent.setup();
    const onSortChange = vi.fn();
    renderHeader({ onSortChange });

    await user.click(screen.getByRole("button", { name: "media.columns.modified" }));

    expect(onSortChange).toHaveBeenCalledWith("created_asc");
  });

  it("marks the active sort column with aria-sort", () => {
    renderHeader({ sort: "size_desc" });

    expect(screen.getByRole("columnheader", { name: "media.columns.size" })).toHaveAttribute("aria-sort", "descending");
  });

  it("keeps lower-priority columns out of narrow layouts", () => {
    renderHeader();

    expect(screen.getByRole("columnheader", { name: "media.columns.size" })).toHaveClass("w-28");
    expect(screen.getByRole("columnheader", { name: "media.columns.size" })).not.toHaveClass("hidden");
    expect(screen.getByRole("columnheader", { name: "media.columns.modified" })).toHaveClass("hidden", "md:table-cell");
    expect(screen.getByRole("columnheader", { name: "media.columns.expires" })).toHaveClass("hidden", "lg:table-cell");
  });

  it("changes the status filter from the status header menu", async () => {
    const user = userEvent.setup();
    const onStatusChange = vi.fn();
    renderHeader({ onStatusChange });

    await user.click(screen.getByRole("button", { name: /media\.filter\.statusLabel/i }));
    await user.click(screen.getByRole("menuitemradio", { name: "media.status.in_use" }));

    expect(onStatusChange).toHaveBeenCalledWith("in_use");
  });

  it("changes the purpose filter from the preview header menu", async () => {
    const user = userEvent.setup();
    const onPurposeChange = vi.fn();
    renderHeader({ onPurposeChange });

    await user.click(screen.getByRole("button", { name: /media\.filter\.purposeLabel/i }));
    await user.click(screen.getByRole("menuitemradio", { name: "media.purpose.audio" }));

    expect(onPurposeChange).toHaveBeenCalledWith("audio");
  });

  it("resolves the all-statuses option back to null", async () => {
    const user = userEvent.setup();
    const onStatusChange = vi.fn();
    renderHeader({ onStatusChange });

    await user.click(screen.getByRole("button", { name: /media\.filter\.statusLabel/i }));
    await user.click(screen.getByRole("menuitemradio", { name: "media.filter.all" }));

    expect(onStatusChange).toHaveBeenCalledWith(null);
  });
});

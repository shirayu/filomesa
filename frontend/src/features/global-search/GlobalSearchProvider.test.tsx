import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { useGlobalSearch } from "@/hooks/useGlobalSearch";
import type { GlobalChatSearchPort } from "@/types/globalChatSearch";
import { GlobalSearchProvider } from "./GlobalSearchProvider";

let lastModalProps: { open: boolean; initialTab: string } | null = null;
const chatSearchPort: GlobalChatSearchPort = {
  searchMessages: vi.fn().mockResolvedValue({ results: [], total_count: 0, offset: 0, limit: 20 }),
  reconcileSession: vi.fn().mockResolvedValue(undefined),
};

vi.mock("./GlobalSearchModal", () => ({
  GlobalSearchModal: (props: { open: boolean; initialTab: string; onOpenChange: (open: boolean) => void }) => {
    lastModalProps = { open: props.open, initialTab: props.initialTab };
    return props.open ? <div data-testid="global-search-modal">{props.initialTab}</div> : null;
  },
}));

const OpenSearchButton = ({ tab }: { tab?: "chat" | "settings" }) => {
  const { openSearch } = useGlobalSearch();
  return (
    <button type="button" onClick={() => openSearch(tab)}>
      open
    </button>
  );
};

describe("GlobalSearchProvider", () => {
  beforeEach(() => {
    lastModalProps = null;
  });

  it("does not mount the modal body until opened (lazy + Suspense)", () => {
    render(
      <GlobalSearchProvider chatSearchPort={chatSearchPort}>
        <div>content</div>
      </GlobalSearchProvider>,
    );

    expect(screen.queryByTestId("global-search-modal")).not.toBeInTheDocument();
  });

  it("openSearch() with no argument opens on the chat tab", async () => {
    const user = userEvent.setup();
    render(
      <GlobalSearchProvider chatSearchPort={chatSearchPort}>
        <OpenSearchButton />
      </GlobalSearchProvider>,
    );

    await user.click(screen.getByRole("button", { name: "open" }));

    await waitFor(() => expect(screen.getByTestId("global-search-modal")).toBeInTheDocument());
    expect(lastModalProps?.initialTab).toBe("chat");
  });

  it('openSearch("settings") opens on the settings tab', async () => {
    const user = userEvent.setup();
    render(
      <GlobalSearchProvider chatSearchPort={chatSearchPort}>
        <OpenSearchButton tab="settings" />
      </GlobalSearchProvider>,
    );

    await user.click(screen.getByRole("button", { name: "open" }));

    await waitFor(() => expect(screen.getByTestId("global-search-modal")).toBeInTheDocument());
    expect(lastModalProps?.initialTab).toBe("settings");
  });

  it("opens the modal from the Ctrl+Shift+F shortcut", async () => {
    const user = userEvent.setup();
    render(
      <GlobalSearchProvider chatSearchPort={chatSearchPort}>
        <div>content</div>
      </GlobalSearchProvider>,
    );

    await user.keyboard("{Control>}{Shift>}F{/Shift}{/Control}");

    await waitFor(() => expect(screen.getByTestId("global-search-modal")).toBeInTheDocument());
    expect(lastModalProps?.initialTab).toBe("chat");
  });
});

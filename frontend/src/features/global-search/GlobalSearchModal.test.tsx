import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render as baseRender, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { I18nextProvider } from "react-i18next";
import { MemoryRouter } from "react-router";
import { beforeEach, describe, expect, it, vi } from "vitest";
import i18n from "@/lib/i18n";
import { GlobalSearchModal } from "./GlobalSearchModal";

let lastChatSearchProps: { query: string } | null = null;
let lastSettingsSearchProps: { query: string } | null = null;

vi.mock("./ChatSearchTab", () => ({
  ChatSearchTab: (props: { query: string; onNavigateToResult: () => void }) => {
    lastChatSearchProps = { query: props.query };
    return <div data-testid="chat-search-tab">{`chat:${props.query}`}</div>;
  },
}));

vi.mock("./SettingsSearchTab", () => ({
  SettingsSearchTab: (props: { query: string; onNavigateToResult: () => void }) => {
    lastSettingsSearchProps = { query: props.query };
    return <div data-testid="settings-search-tab">{`settings:${props.query}`}</div>;
  },
}));

const renderModal = (props: Partial<React.ComponentProps<typeof GlobalSearchModal>> = {}) => {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const onOpenChange = vi.fn();
  const defaultProps: React.ComponentProps<typeof GlobalSearchModal> = {
    open: true,
    onOpenChange,
    initialTab: "chat",
  };
  const utils = baseRender(
    <I18nextProvider i18n={i18n}>
      <QueryClientProvider client={queryClient}>
        <MemoryRouter>
          <GlobalSearchModal {...defaultProps} {...props} />
        </MemoryRouter>
      </QueryClientProvider>
    </I18nextProvider>,
  );
  return { ...utils, onOpenChange };
};

describe("GlobalSearchModal", () => {
  beforeEach(() => {
    lastChatSearchProps = null;
    lastSettingsSearchProps = null;
  });

  it("opens on the chat tab with an empty query by default", () => {
    renderModal({ initialTab: "chat" });

    expect(screen.getByTestId("chat-search-tab")).toBeInTheDocument();
    expect(lastChatSearchProps?.query).toBe("");
  });

  it("opens on the settings tab with an empty query when requested", async () => {
    renderModal({ initialTab: "settings" });

    // Radix Tabs only mounts the active tab's content by default.
    await waitFor(() => expect(screen.getByTestId("settings-search-tab")).toBeInTheDocument());
    expect(lastSettingsSearchProps?.query).toBe("");
  });

  it("preserves the same query text across a tab switch", async () => {
    const user = userEvent.setup();
    renderModal({ initialTab: "chat" });

    await user.type(screen.getByTestId("global-search-input"), "hello");
    expect(lastChatSearchProps?.query).toBe("hello");

    await user.click(screen.getByRole("tab", { name: "Settings" }));

    await waitFor(() => expect(lastSettingsSearchProps?.query).toBe("hello"));
  });

  it("clears the shared query from the search field", async () => {
    const user = userEvent.setup();
    renderModal();

    const input = screen.getByTestId("global-search-input");
    await user.type(input, "models");
    await user.click(screen.getByRole("button", { name: "Clear search" }));

    expect(input).toHaveValue("");
    expect(lastChatSearchProps?.query).toBe("");
  });

  it("does not mount either search tab while closed (hidden-query gate)", () => {
    renderModal({ open: false });

    expect(screen.queryByTestId("chat-search-tab")).not.toBeInTheDocument();
    expect(screen.queryByTestId("settings-search-tab")).not.toBeInTheDocument();
  });
});

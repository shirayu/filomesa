import { act, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useEffect, useState } from "react";
import { Route, Routes } from "react-router";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { getNavigationItem, LocationProbe, renderMainLayout } from "@/components/layout/MainLayout.testUtils";
import { ROUTES } from "@/constants/routes.gen";
import { CrossTabEventProvider } from "@/services/CrossTabEventProvider";
import { createNavigationInteraction } from "@/test/utils/events";
import { mockChatUrlParams, mockUseChat, resetMocks } from "./chat.mocks";
import { ChatPage } from "./chat.productionComposition";

const TEMP_TITLE = "Temporary title";

type TestMessage = {
  id: string;
  role: string;
  parts: Array<{ type: string; text: string }>;
};

const setMockMessages = (messages: TestMessage[]) => {
  mockUseChat.messages = messages;
  mockUseChat.chatTree = { roots: [], nodeMap: new Map() };
};

const createMessage = () => ({
  id: "message-1",
  role: "user",
  parts: [{ type: "text", text: "hello" }],
});

const ProductionChat = ({ onReady }: { onReady: (rerender: () => void) => void }) => {
  const [, setRevision] = useState(0);

  useEffect(() => {
    onReady(() => setRevision((revision) => revision + 1));
  }, [onReady]);

  return (
    <CrossTabEventProvider>
      <ChatPage />
      <LocationProbe />
    </CrossTabEventProvider>
  );
};

const renderProductionChat = (onReady: (rerender: () => void) => void) => {
  mockChatUrlParams.params = { temp: true };

  return renderMainLayout({
    initialEntries: [`${ROUTES.CHAT}?temp=true`],
    children: (
      <Routes>
        <Route path={ROUTES.CHAT} element={<ProductionChat onReady={onReady} />} />
      </Routes>
    ),
  });
};

const seedTemporaryTitle = async (rerender: () => void) => {
  const user = userEvent.setup();

  setMockMessages([createMessage()]);
  act(() => rerender());

  const editTitleButton = await screen.findByTitle("chat.sessions.editTitle");
  await user.click(editTitleButton);
  const titleInput = screen.getByPlaceholderText("chat.sessions.titlePlaceholder");
  await user.clear(titleInput);
  await user.type(titleInput, TEMP_TITLE);
  await user.click(screen.getByRole("button", { name: "common.actions.save" }));

  await waitFor(() => {
    expect(screen.getByText(TEMP_TITLE)).toBeInTheDocument();
    // document.title must never reflect temp chat content (see tempChatInProgress),
    // even though the in-page title editor shows it.
    expect(document.title).toBe("chat.actions.tempChatInProgress");
  });

  return user;
};

const clickNewChat = async () => {
  await waitFor(() => {
    expect(getNavigationItem("chat.actions.newChat")?.onClick).toBeTypeOf("function");
  });

  act(() => {
    getNavigationItem("chat.actions.newChat")?.onClick?.(createNavigationInteraction());
  });
};

// mockChatUrlParams (unlike the real useChatUrlParams, which derives params from the router)
// is a static object that does not react to navigate() calls, so once a confirmed "New Chat"
// navigation has actually landed on a URL without ?temp=true, it must be updated by hand to
// keep isTempMode consistent with the navigated-to location.
const settleTempParamAfterNavigation = (rerender: () => void) => {
  mockChatUrlParams.params = {};
  act(() => rerender());
};

describe("ChatPage temporary reset production composition", () => {
  beforeEach(() => {
    resetMocks();
    mockUseChat.clearChat = vi.fn(() => setMockMessages([]));
    document.title = "FiloMesa";
  });

  it("clears an empty-message temporary title before unguarded New Chat navigation", async () => {
    let rerender!: () => void;
    const rendered = renderProductionChat((nextRerender) => {
      rerender = nextRerender;
    });
    await waitFor(() => expect(rerender).toBeTypeOf("function"));
    await seedTemporaryTitle(rerender);
    setMockMessages([]);
    act(() => rerender());
    await waitFor(() => expect(screen.getByTestId("message-count")).toHaveTextContent("0"));

    await clickNewChat();
    settleTempParamAfterNavigation(rerender);

    await waitFor(() => {
      expect(screen.getByTestId("location-probe")).toHaveTextContent(ROUTES.CHAT);
      expect(screen.getByTestId("message-count")).toHaveTextContent("0");
      expect(screen.queryByText(TEMP_TITLE)).not.toBeInTheDocument();
      expect(document.title).toBe("chat.actions.newChat");
    });
    expect(mockUseChat.clearChat).toHaveBeenCalled();
    rendered.unmount();
  });

  it("resets messages and title after confirming guarded New Chat navigation", async () => {
    let rerender!: () => void;
    const rendered = renderProductionChat((nextRerender) => {
      rerender = nextRerender;
    });
    await waitFor(() => expect(rerender).toBeTypeOf("function"));

    const user = await seedTemporaryTitle(rerender);
    await waitFor(() => expect(screen.getAllByTitle("chat.actions.saveToChat").length).toBeGreaterThan(0));
    await clickNewChat();

    expect(screen.getByText("chat.actions.resetTempChatConfirmTitle")).toBeInTheDocument();
    expect(screen.getByTestId("location-probe")).toHaveTextContent(`${ROUTES.CHAT}?temp=true`);
    expect(screen.getByTestId("message-count")).toHaveTextContent("1");
    expect(screen.getByText(TEMP_TITLE)).toBeInTheDocument();
    expect(document.title).toBe("chat.actions.tempChatInProgress");

    await user.click(screen.getByRole("button", { name: "chat.actions.resetTempChatConfirm" }));
    settleTempParamAfterNavigation(rerender);

    await waitFor(() => {
      expect(screen.getByTestId("location-probe")).toHaveTextContent(ROUTES.CHAT);
      expect(screen.getByTestId("message-count")).toHaveTextContent("0");
      expect(screen.queryByText(TEMP_TITLE)).not.toBeInTheDocument();
      expect(document.title).toBe("chat.actions.newChat");
    });
    rendered.unmount();
  });

  it("preserves every temporary surface when guarded New Chat navigation is cancelled", async () => {
    let rerender!: () => void;
    const rendered = renderProductionChat((nextRerender) => {
      rerender = nextRerender;
    });
    await waitFor(() => expect(rerender).toBeTypeOf("function"));

    const user = await seedTemporaryTitle(rerender);
    await waitFor(() => expect(screen.getAllByTitle("chat.actions.saveToChat").length).toBeGreaterThan(0));
    const clearCallsBeforeNavigation = mockUseChat.clearChat.mock.calls.length;
    await clickNewChat();
    await user.click(screen.getByRole("button", { name: "common.actions.cancel" }));

    expect(screen.getByTestId("location-probe")).toHaveTextContent(`${ROUTES.CHAT}?temp=true`);
    expect(screen.getByTestId("message-count")).toHaveTextContent("1");
    expect(screen.getByText(TEMP_TITLE)).toBeInTheDocument();
    expect(document.title).toBe("chat.actions.tempChatInProgress");
    expect(mockUseChat.clearChat).toHaveBeenCalledTimes(clearCallsBeforeNavigation);
    rendered.unmount();
  });
});

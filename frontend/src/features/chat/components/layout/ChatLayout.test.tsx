import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import React, { type ComponentProps } from "react";
import { describe, expect, it, vi } from "vitest";
import { MobileParametersProvider, type MobileParametersTab, useMobileParameters } from "@/hooks/useMobileParameters";
import { ChatLayout } from "./ChatLayout";

vi.mock("react-i18next", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-i18next")>()),
  useTranslation: () => ({
    t: (key: string) => key,
  }),
}));

const SheetOpenContext = React.createContext(false);

vi.mock("@/components/ui/sheet", () => ({
  Sheet: ({ open = false, children }: { open?: boolean; children: React.ReactNode }) => (
    <SheetOpenContext.Provider value={open}>{children}</SheetOpenContext.Provider>
  ),
  SheetContent: ({ children }: { children: React.ReactNode }) => {
    const open = React.useContext(SheetOpenContext);
    return open ? <div data-testid="mobile-parameters-sheet">{children}</div> : null;
  },
}));

const createProps = (): ComponentProps<typeof ChatLayout> => ({
  header: <div data-testid="header-content">header</div>,
  messageList: <div data-testid="message-list">messages</div>,
  workflowInteractionBar: <div data-testid="workflow-interaction-bar">interactions</div>,
  composer: {
    notice: <div data-testid="composer-notice">notice</div>,
    content: <div data-testid="composer">composer</div>,
  },
  floatingElements: <div data-testid="floating">floating</div>,
  parametersPanel: <div data-testid="parameters-panel">panel</div>,
});

const MobileParametersOpenerButton = ({ tab }: { tab?: MobileParametersTab }) => {
  const { openParameters } = useMobileParameters();

  return (
    <button type="button" data-testid={`open-parameters-${tab ?? "default"}`} onClick={() => openParameters(tab)}>
      open
    </button>
  );
};

const TestParametersPanel = ({ defaultTab = "workflows" }: { defaultTab?: MobileParametersTab }) => (
  <div data-testid="parameters-panel" data-default-tab={defaultTab}>
    panel
  </div>
);

describe("ChatLayout", () => {
  const renderChatLayout = (props: ComponentProps<typeof ChatLayout> = createProps()) =>
    render(
      <MobileParametersProvider>
        <ChatLayout {...props} />
      </MobileParametersProvider>,
    );

  it("Card container has min-h-0 so large content cannot push the composer off-screen", () => {
    renderChatLayout();

    // The composer sits inside CardContent, which is inside the Card div.
    // Card must have min-h-0; without it, flex-1 + min-height:auto causes the
    // Card to expand to its content height, pushing the composer below the viewport.
    const composer = screen.getByTestId("composer");
    const cardContent = composer.parentElement; // CardContent div
    const card = cardContent?.parentElement; // Card div

    expect(card).toHaveClass("min-h-0");
  });

  it("renders provided sections", () => {
    const props = createProps();
    renderChatLayout(props);

    expect(screen.getByTestId("header-content")).toBeInTheDocument();
    expect(screen.getByTestId("message-list")).toBeInTheDocument();
    expect(screen.getByTestId("workflow-interaction-bar")).toBeInTheDocument();
    expect(screen.getByTestId("composer-notice")).toBeInTheDocument();
    expect(screen.getByTestId("composer")).toBeInTheDocument();
    expect(screen.getByTestId("floating")).toBeInTheDocument();
    expect(screen.getByTestId("parameters-panel")).toBeInTheDocument();
  });

  it("renders the session notice immediately before the composer", () => {
    renderChatLayout();

    const content = screen.getByTestId("message-list").parentElement;
    expect(content?.children[0]).toBe(screen.getByTestId("message-list"));
    expect(content?.children[1]).toBe(screen.getByTestId("workflow-interaction-bar"));
    expect(content?.children[3]).toBe(screen.getByTestId("composer-notice"));
    expect(content?.children[4]).toBe(screen.getByTestId("composer"));
  });

  it("removes the desktop gap when the parameters panel is unpinned", () => {
    renderChatLayout({ ...createProps(), parametersPanelPinned: false });

    const layout = screen.getByTestId("chat-layout-header").parentElement?.parentElement?.parentElement;

    expect(layout).toHaveClass("lg:flex-row");
    expect(layout).not.toHaveClass("lg:gap-4");
  });

  it("passes the requested execution tab to the mobile parameters panel", async () => {
    const user = userEvent.setup();
    const props = {
      ...createProps(),
      parametersPanel: <TestParametersPanel />,
    };

    render(
      <MobileParametersProvider>
        <MobileParametersOpenerButton tab="execution" />
        <ChatLayout {...props} />
      </MobileParametersProvider>,
    );

    await user.click(screen.getByTestId("open-parameters-execution"));

    expect(screen.getAllByTestId("parameters-panel")[1]).toHaveAttribute("data-default-tab", "execution");
  });

  it("passes the requested debug-log tab to the mobile parameters panel", async () => {
    const user = userEvent.setup();
    const props = {
      ...createProps(),
      parametersPanel: <TestParametersPanel />,
    };

    render(
      <MobileParametersProvider>
        <MobileParametersOpenerButton tab="debug-log" />
        <ChatLayout {...props} />
      </MobileParametersProvider>,
    );

    await user.click(screen.getByTestId("open-parameters-debug-log"));

    expect(screen.getAllByTestId("parameters-panel")[1]).toHaveAttribute("data-default-tab", "debug-log");
  });
});

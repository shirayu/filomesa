import { act, render, screen } from "@testing-library/react";
import { useState } from "react";
import { describe, expect, it } from "vitest";
import { useMobileShellLabel } from "@/hooks/useMobileShellLabel";
import { renderMainLayout, setMatchMedia } from "./MainLayout.testUtils";

const SessionTitleRegistrant = ({ title }: { title: string | undefined }) => {
  useMobileShellLabel(title);
  return <div>page content</div>;
};

const SessionTitleTransition = () => {
  const [title, setTitle] = useState("First title");
  return (
    <div>
      <button type="button" onClick={() => setTitle("Second title")}>
        advance
      </button>
      <SessionTitleRegistrant title={title} />
    </div>
  );
};

describe("MainLayout mobile shell label", () => {
  it("falls back to the route label when no page overrides it", () => {
    setMatchMedia(false);
    renderMainLayout({ initialEntries: ["/chat"] });

    expect(screen.getByTestId("global-mobile-header")).toHaveTextContent("chat.actions.newChat");
  });

  it("uses the page-provided label instead of the static route label", () => {
    setMatchMedia(false);
    renderMainLayout({
      initialEntries: ["/chat/session-1"],
      children: <SessionTitleRegistrant title="My chat session" />,
    });

    expect(screen.getByTestId("global-mobile-header")).toHaveTextContent("My chat session");
  });

  it("restores the route label once the page unmounts its override", () => {
    setMatchMedia(false);
    const { unmount } = renderMainLayout({
      initialEntries: ["/chat/session-1"],
      children: <SessionTitleRegistrant title="My chat session" />,
    });

    expect(screen.getByTestId("global-mobile-header")).toHaveTextContent("My chat session");

    unmount();

    renderMainLayout({ initialEntries: ["/chat/session-1"] });
    expect(screen.getByTestId("global-mobile-header")).toHaveTextContent("chat.actions.newChat");
  });

  it("does not throw when a page calls useMobileShellLabel outside MainLayout", () => {
    expect(() => render(<SessionTitleRegistrant title="Untethered" />)).not.toThrow();
  });

  it("updates the label live as the page's title value changes", () => {
    setMatchMedia(false);
    renderMainLayout({
      initialEntries: ["/chat/session-1"],
      children: <SessionTitleTransition />,
    });

    expect(screen.getByTestId("global-mobile-header")).toHaveTextContent("First title");

    act(() => {
      screen.getByRole("button", { name: "advance" }).click();
    });

    expect(screen.getByTestId("global-mobile-header")).toHaveTextContent("Second title");
  });
});

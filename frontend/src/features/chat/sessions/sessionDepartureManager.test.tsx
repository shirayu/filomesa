import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useEffect, useState } from "react";
import { MemoryRouter, useLocation } from "react-router";
import { describe, expect, it, vi } from "vitest";
import { buildSessionId } from "@/test/utils/semantic-type-builders";
import type { SessionId } from "@/types/semantic-types.gen";
import { SessionDepartureProvider } from "./sessionDepartureManager";
import { useChatSessionDeparture } from "./useChatSessionDeparture";

const SessionDepartureTrigger = ({ sessionId, clearChat }: { sessionId: SessionId; clearChat: () => void }) => {
  const [currentSessionId, setCurrentSessionId] = useState<SessionId | undefined>(undefined);
  const { departureCommand, registerClearChat } = useChatSessionDeparture(currentSessionId, setCurrentSessionId);

  useEffect(() => registerClearChat(clearChat), [clearChat, registerClearChat]);

  return (
    <button type="button" onClick={() => departureCommand?.(sessionId, "session-gone")}>
      depart
    </button>
  );
};

const LocationProbe = () => {
  const location = useLocation();
  return <div data-testid="location">{location.pathname}</div>;
};

describe("SessionDepartureProvider", () => {
  it("uses the route session when the page session state is not synchronized", async () => {
    const sessionId = buildSessionId();
    const queryClient = new QueryClient();
    const clearChat = vi.fn();
    const user = userEvent.setup();

    render(
      <QueryClientProvider client={queryClient}>
        <MemoryRouter initialEntries={[`/chat/${sessionId}`]}>
          <SessionDepartureProvider>
            <SessionDepartureTrigger sessionId={sessionId} clearChat={clearChat} />
            <LocationProbe />
          </SessionDepartureProvider>
        </MemoryRouter>
      </QueryClientProvider>,
    );

    await user.click(screen.getByRole("button", { name: "depart" }));

    expect(clearChat).toHaveBeenCalledOnce();
    expect(screen.getByTestId("location")).toHaveTextContent("/chat");
  });
});

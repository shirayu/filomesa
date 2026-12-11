import { act, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type React from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { buildSessionId } from "@/test/utils/semantic-type-builders";
import { render } from "@/test/utils/test-utils";
import { trustedWireModelId } from "@/types/semantic-types.gen";
import { InlineTitleEditor } from "./InlineTitleEditor";

const candidateMutation = vi.hoisted(() => ({ mutate: vi.fn(), isPending: false }));
const mockHandleError = vi.hoisted(() => vi.fn());

vi.mock("@/features/chat/sessions/useChatSessionQueries", () => ({
  useUpdateChatSessionTitle: () => ({ mutate: vi.fn(), isPending: false }),
  useDeleteChatSession: () => ({ mutate: vi.fn(), isPending: false }),
}));
vi.mock("@/features/chat/sessions/useChatSessionTitleQueries", () => ({
  useGenerateMultipleTitles: () => candidateMutation,
}));
vi.mock("@/hooks/api/useApiErrorHandler", () => ({
  useApiErrorHandler: () => ({ handleError: mockHandleError, handleSuccess: vi.fn() }),
}));
vi.mock("@/features/chat/sessions/TitleSelectionDialog", () => ({
  TitleSelectionPopover: ({ children }: { children: React.ReactNode }) => <div>{children}</div>,
}));

type Callbacks = { onSuccess?: (titles: string[]) => void; onError?: (error: unknown) => void };

const renderEditor = (autoTitle?: { isGenerating: boolean; stop: () => void }) =>
  render(
    <InlineTitleEditor
      title={{ currentTitle: "Current", fallbackTitle: "Untitled" }}
      context={{ sessionId: buildSessionId("s1"), canSendMessage: true, selectedModel: trustedWireModelId("m") }}
      generation={{ messages: [], automationWorkflows: [], autoTitle }}
    />,
  );

describe("InlineTitleEditor title generation progress and Stop", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    candidateMutation.isPending = false;
  });

  it("shows automatic generation progress with a Stop control that calls the owner's stop", async () => {
    const stop = vi.fn();
    const { rerender } = renderEditor({ isGenerating: true, stop });

    expect(screen.getByTestId("auto-title-generating")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Stop generating title" }));
    expect(stop).toHaveBeenCalledOnce();

    rerender(
      <InlineTitleEditor
        title={{ currentTitle: "Current", fallbackTitle: "Untitled" }}
        context={{ sessionId: buildSessionId("s1"), canSendMessage: true, selectedModel: trustedWireModelId("m") }}
        generation={{ messages: [], automationWorkflows: [], autoTitle: { isGenerating: false, stop } }}
      />,
    );
    expect(screen.queryByTestId("auto-title-generating")).not.toBeInTheDocument();
  });

  it("stops candidate generation without a notification and ignores the late result", async () => {
    candidateMutation.isPending = true;
    let callbacks: Callbacks = {};
    let signal: AbortSignal | undefined;
    candidateMutation.mutate.mockImplementation((variables: { signal?: AbortSignal }, options: Callbacks) => {
      signal = variables.signal;
      callbacks = options;
    });
    const { rerender } = renderEditor();
    candidateMutation.isPending = false;
    rerender(
      <InlineTitleEditor
        title={{ currentTitle: "Current", fallbackTitle: "Untitled" }}
        context={{ sessionId: buildSessionId("s1"), canSendMessage: true, selectedModel: trustedWireModelId("m") }}
        generation={{ messages: [], automationWorkflows: [] }}
      />,
    );
    await userEvent.click(screen.getByTitle("Generate title options"));
    candidateMutation.isPending = true;
    rerender(
      <InlineTitleEditor
        title={{ currentTitle: "Current", fallbackTitle: "Untitled" }}
        context={{ sessionId: buildSessionId("s1"), canSendMessage: true, selectedModel: trustedWireModelId("m") }}
        generation={{ messages: [], automationWorkflows: [], autoTitle: undefined }}
      />,
    );
    const stopButton = screen.getByRole("button", { name: "Stop generating title" });

    await userEvent.click(stopButton);
    expect(signal?.aborted).toBe(true);
    expect(screen.queryByRole("button", { name: "Stop generating title" })).not.toBeInTheDocument();

    act(() => {
      callbacks.onError?.(new DOMException("aborted", "AbortError"));
      callbacks.onSuccess?.(["Late"]);
    });
    expect(mockHandleError).not.toHaveBeenCalled();
  });

  it("still reports a candidate failure that is not a Stop", async () => {
    let callbacks: Callbacks = {};
    candidateMutation.mutate.mockImplementation((_variables: unknown, options: Callbacks) => {
      callbacks = options;
    });
    renderEditor();
    await userEvent.click(screen.getByTitle("Generate title options"));
    const error = new TypeError("Failed to fetch");

    act(() => callbacks.onError?.(error));

    expect(mockHandleError).toHaveBeenCalledWith(
      error,
      expect.any(String),
      "chat-title-generate-multiple",
      "client-coded",
    );
  });
});

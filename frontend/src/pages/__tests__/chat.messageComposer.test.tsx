import { QueryClient } from "@tanstack/react-query";
import { act, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it } from "vitest";
import { createTree, mockMessageListRender, mockUseChat, resetMocks } from "./chat.mocks";

describe("ChatPage - Message Composer", () => {
  let queryClient: QueryClient;

  const renderWithProviders = async (options?: { initialEntries?: string[] }) => {
    let result!: ReturnType<typeof render>;
    await act(async () => {
      result = render(createTree(queryClient, options?.initialEntries));
    });
    return result;
  };

  beforeEach(() => {
    resetMocks();
    queryClient = new QueryClient({
      defaultOptions: {
        queries: { retry: false },
        mutations: { retry: false },
      },
    });
  });

  it("should call sendMessage when input has content", async () => {
    const user = userEvent.setup();
    await renderWithProviders();

    const input = screen.getByTestId("chat-input");
    const sendButton = screen.getByTestId("send-button");

    await user.type(input, "Hello world");
    await user.click(sendButton);

    expect(mockUseChat.sendMessage).toHaveBeenCalledWith("Hello world", "user", {
      shouldGenerateResponse: true,
      attachmentParts: undefined,
      onAdmitted: expect.any(Function),
    });
  });

  it("should clear input after sending message", async () => {
    const user = userEvent.setup();
    await renderWithProviders();

    const input = screen.getByTestId("chat-input");
    const sendButton = screen.getByTestId("send-button");

    await user.type(input, "Hello world");
    await user.click(sendButton);

    await waitFor(() => {
      expect(input).toHaveValue("");
    });
  });

  it("should show stop button when loading", async () => {
    mockUseChat.isLoading = true;
    await renderWithProviders();

    const stopButton = screen.getByTestId("stop-button");
    expect(stopButton).toBeInTheDocument();
    expect(screen.queryByTestId("send-button")).not.toBeInTheDocument();
  });

  it("should call stopMessage when stop button is clicked", async () => {
    const user = userEvent.setup();
    mockUseChat.isLoading = true;
    await renderWithProviders();

    const stopButton = screen.getByTestId("stop-button");
    await user.click(stopButton);

    expect(mockUseChat.stopMessage).toHaveBeenCalledTimes(1);
  });

  it("should not re-render message list while typing", async () => {
    const user = userEvent.setup();
    await renderWithProviders();

    const input = screen.getByTestId("chat-input");
    const renderCountBeforeTyping = mockMessageListRender.mock.calls.length;

    await user.type(input, "typing to measure renders");

    expect(mockMessageListRender.mock.calls.length).toBe(renderCountBeforeTyping);
  });
});

describe("ChatPage - Parameters Panel", () => {
  let queryClient: QueryClient;

  const renderWithProviders = async (options?: { initialEntries?: string[] }) => {
    let result!: ReturnType<typeof render>;
    await act(async () => {
      result = render(createTree(queryClient, options?.initialEntries));
    });
    return result;
  };

  beforeEach(() => {
    resetMocks();
    queryClient = new QueryClient({
      defaultOptions: {
        queries: { retry: false },
        mutations: { retry: false },
      },
    });
  });

  it("should render parameters panel by default", async () => {
    await renderWithProviders();

    expect(screen.getByTestId("parameters-panel")).toBeInTheDocument();
  });
});

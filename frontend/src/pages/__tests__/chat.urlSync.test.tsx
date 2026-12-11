import { QueryClient } from "@tanstack/react-query";
import { act, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it } from "vitest";
import { createTree, mockChatUrlParams, mockModelsHook, resetMocks } from "./chat.mocks";

describe("ChatPage - URL Synchronization Safeguards", () => {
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

  it("should sync state changes to URL when user changes model on new chat", async () => {
    const { rerender } = await renderWithProviders();
    const user = userEvent.setup();

    await user.click(screen.getAllByRole("combobox")[0]);
    await user.click(screen.getByRole("button", { name: /GPT-4/ }));

    expect(mockModelsHook.selectModel).toHaveBeenCalledWith("gpt-4");

    mockModelsHook.selectedModel = "gpt-4";
    await act(async () => {
      rerender(createTree(queryClient));
    });

    await waitFor(() => {
      expect(mockChatUrlParams.mergeChatParams).toHaveBeenCalledWith(expect.objectContaining({ model: "gpt-4" }));
    });
  });

  it("should apply URL parameters to state on mount", async () => {
    mockChatUrlParams.params = { model: "gpt-4" };

    await renderWithProviders();

    await waitFor(() => {
      expect(mockModelsHook.selectModel).toHaveBeenCalledWith("gpt-4", { persist: false });
    });
  });

  it("should handle multiple rerenders without URL updates", async () => {
    mockChatUrlParams.params = { model: "gpt-4" };
    mockModelsHook.selectedModel = "gpt-4";

    const { rerender } = await renderWithProviders();
    mockChatUrlParams.mergeChatParams.mockClear();

    await act(async () => {
      rerender(createTree(queryClient));
      rerender(createTree(queryClient));
      rerender(createTree(queryClient));
    });

    expect(mockChatUrlParams.mergeChatParams).not.toHaveBeenCalled();
  });
});

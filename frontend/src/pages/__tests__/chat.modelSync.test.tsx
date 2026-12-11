import { QueryClient } from "@tanstack/react-query";
import { act, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ROUTES } from "@/constants/routes.gen";
import { createTree, mockChatUrlParams, mockModelsHook, mockUserSetting, resetMocks } from "./chat.mocks";

describe("ChatPage - Header Controls", () => {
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

  it("should render model selector and memo trigger", async () => {
    await renderWithProviders();

    expect(screen.getAllByRole("combobox").length).toBeGreaterThan(0);
    expect(screen.getAllByTestId("model-annotation-popover").length).toBeGreaterThan(0);
  });

  it("should add default model to URL on initial render", async () => {
    mockUserSetting.setting.settings.model_runtime.default_model = "gpt-4";
    mockModelsHook.selectedModel = "gpt-4";
    mockModelsHook.availableModels = [
      { id: "gpt-3.5-turbo", name: "GPT-3.5 Turbo" },
      { id: "gpt-4", name: "GPT-4" },
    ];
    mockChatUrlParams.params = {};
    mockChatUrlParams.mergeChatParams = vi.fn();

    await renderWithProviders();

    await waitFor(() => {
      expect(mockChatUrlParams.mergeChatParams).toHaveBeenCalledWith(expect.objectContaining({ model: "gpt-4" }));
    });
  });

  it("should keep selection when filter excludes current model", async () => {
    mockModelsHook.selectedModel = "gpt-4";
    mockModelsHook.availableModels = [
      { id: "gpt-3.5-turbo", name: "GPT-3.5 Turbo" },
      { id: "gpt-4", name: "GPT-4" },
    ];

    await renderWithProviders();
    mockModelsHook.selectModel.mockClear();

    const user = userEvent.setup();
    await user.click(screen.getAllByRole("combobox")[0]);

    const filterInput = await screen.findByPlaceholderText("chat.models.filterPlaceholder");
    await user.type(filterInput, "notmatching");
    await user.keyboard("{Escape}");

    expect(mockModelsHook.selectModel).not.toHaveBeenCalled();
  });

  it("should apply model from URL parameter to state", async () => {
    mockChatUrlParams.params = { model: "gpt-4" };
    mockModelsHook.availableModels = [
      { id: "gpt-3.5-turbo", name: "GPT-3.5 Turbo" },
      { id: "gpt-4", name: "GPT-4" },
    ];

    await renderWithProviders();

    await waitFor(() => {
      expect(mockModelsHook.selectModel).toHaveBeenCalledWith("gpt-4", { persist: false });
    });
  });

  it("should apply explicit model param when viewing existing session", async () => {
    mockChatUrlParams.params = { model: "gpt-4" };

    await renderWithProviders({
      initialEntries: [`${ROUTES.CHAT}/00000000-0000-4000-8000-000000000123?model=gpt-4`],
    });

    await waitFor(() => {
      expect(mockModelsHook.selectModel).toHaveBeenCalledWith("gpt-4", { persist: false });
    });
  });
});

import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { render } from "@/test/utils/test-utils";
import { ChatImportPage } from "./chat-import";

const { mockHandleImportFromFile, mockUseChatImport, mockNotify } = vi.hoisted(() => ({
  mockHandleImportFromFile: vi.fn(),
  mockUseChatImport: vi.fn(),
  mockNotify: vi.fn(),
}));

vi.mock("react-i18next", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-i18next")>()),
  useTranslation: () => ({ t: (key: string) => key }),
}));
vi.mock("@/hooks/usePageTitle", () => ({ usePageTitle: vi.fn() }));
vi.mock("@/hooks/useNotifications", () => ({
  useNotificationActions: () => ({ notify: mockNotify }),
}));
vi.mock("@/features/chat/import-export/useChatImport", () => ({
  useChatImport: (...args: unknown[]) => mockUseChatImport(...args),
}));

const getFileInput = (): HTMLInputElement => screen.getByTestId<HTMLInputElement>("chat-import-file-input");

describe("ChatImportPage", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mockUseChatImport.mockReturnValue({
      handleImportFromFile: mockHandleImportFromFile,
      handleImportFromData: vi.fn(),
      isImporting: false,
    });
  });

  it("opens the hidden file input when the import button is clicked", async () => {
    const user = userEvent.setup();
    render(<ChatImportPage />);

    const input = getFileInput();
    const click = vi.spyOn(input, "click").mockImplementation(() => {});

    await user.click(screen.getByTestId("chat-import-trigger"));

    expect(click).toHaveBeenCalledOnce();
  });

  it("forwards the selected archive to the existing import hook", async () => {
    mockHandleImportFromFile.mockResolvedValue(undefined);
    const user = userEvent.setup();
    render(<ChatImportPage />);

    const file = new File(["zip-bytes"], "chat-export.zip", { type: "application/zip" });
    await user.upload(getFileInput(), file);

    await vi.waitFor(() => {
      expect(mockHandleImportFromFile).toHaveBeenCalledWith(file);
    });
  });

  it("shows a success toast once the import hook reports success", async () => {
    mockUseChatImport.mockImplementation((onSuccess?: (message: string) => void) => {
      mockHandleImportFromFile.mockImplementation(async () => {
        onSuccess?.("Chat imported successfully");
      });
      return { handleImportFromFile: mockHandleImportFromFile, handleImportFromData: vi.fn(), isImporting: false };
    });
    const user = userEvent.setup();
    render(<ChatImportPage />);

    const file = new File(["zip-bytes"], "chat-export.zip", { type: "application/zip" });
    await user.upload(getFileInput(), file);

    await vi.waitFor(() => {
      expect(mockNotify).toHaveBeenCalledWith(expect.objectContaining({ level: "success" }));
    });
  });

  it("does not show a success toast when the import hook rejects", async () => {
    mockHandleImportFromFile.mockRejectedValue(new Error("failed"));
    const user = userEvent.setup();
    render(<ChatImportPage />);

    const file = new File(["zip-bytes"], "chat-export.zip", { type: "application/zip" });
    await user.upload(getFileInput(), file);

    await vi.waitFor(() => {
      expect(mockHandleImportFromFile).toHaveBeenCalledWith(file);
    });
    expect(mockNotify).not.toHaveBeenCalled();
  });

  it("disables the trigger and shows the importing label while an import is in flight", () => {
    mockUseChatImport.mockReturnValue({
      handleImportFromFile: mockHandleImportFromFile,
      handleImportFromData: vi.fn(),
      isImporting: true,
    });

    render(<ChatImportPage />);

    expect(screen.getByTestId("chat-import-trigger")).toBeDisabled();
    expect(screen.getByText("chatImport.importing")).toBeInTheDocument();
  });
});

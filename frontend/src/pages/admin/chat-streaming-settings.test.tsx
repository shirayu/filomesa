import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ROUTES } from "@/constants/routes.gen";
import { useSystemSettings } from "@/hooks/resources/useSettings";
import { usePageTitle } from "@/hooks/usePageTitle";
import { createMockQuerySuccess, render } from "@/test/utils/test-utils";
import type { SystemSettingsResponse } from "@/types/api/types.gen";
import { settings } from "./adminSettings.testUtils";
import { AdminChatStreamingSettingsPage } from "./chat-streaming-settings";

const mockChatStreamingMutateAsync = vi.hoisted(() => vi.fn());
const mockMaintenanceMutateAsync = vi.hoisted(() => vi.fn());

vi.mock("@/hooks/resources/useSettings", () => ({
  useSystemSettings: vi.fn(),
  useUpdateMaintenanceSettings: vi.fn(() => ({ isPending: false, mutateAsync: mockMaintenanceMutateAsync })),
  useUpdateChatStreamingSettings: vi.fn(() => ({ isPending: false, mutateAsync: mockChatStreamingMutateAsync })),
}));

vi.mock("@/hooks/usePageTitle", () => ({ usePageTitle: vi.fn() }));

describe("AdminChatStreamingSettingsPage", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mockChatStreamingMutateAsync.mockResolvedValue(settings);
    mockMaintenanceMutateAsync.mockResolvedValue(settings.maintenance);
    vi.mocked(useSystemSettings).mockReturnValue(
      createMockQuerySuccess<SystemSettingsResponse | undefined, never>(settings),
    );
  });

  it("shows only the chat streaming form with its stored value", () => {
    render(<AdminChatStreamingSettingsPage />);

    expect(usePageTitle).toHaveBeenCalledWith("Chat Streaming Settings");
    expect(screen.getByRole("spinbutton", { name: "Abort Persistence Timeout (seconds)" })).toHaveValue(5);
    expect(screen.queryByText("CORS Settings")).not.toBeInTheDocument();
    expect(screen.queryByRole("spinbutton", { name: "Batch Limit" })).not.toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Admin Dashboard" })).toHaveAttribute("href", ROUTES.ADMIN_ROOT);
  });

  it("saves the chat streaming timeout independently", async () => {
    const user = userEvent.setup();
    render(<AdminChatStreamingSettingsPage />);

    const timeoutInput = screen.getByRole("spinbutton", { name: "Abort Persistence Timeout (seconds)" });
    fireEvent.change(timeoutInput, { target: { value: "17" } });
    await user.click(screen.getByRole("button", { name: "Save" }));

    await waitFor(() => expect(mockChatStreamingMutateAsync).toHaveBeenCalledOnce());
    expect(mockChatStreamingMutateAsync).toHaveBeenCalledWith({ abort_persist_timeout_seconds: 17 });
    expect(mockMaintenanceMutateAsync).not.toHaveBeenCalled();
  });

  it("discards an unsaved timeout edit", async () => {
    const user = userEvent.setup();
    render(<AdminChatStreamingSettingsPage />);

    const timeoutInput = screen.getByRole("spinbutton", { name: "Abort Persistence Timeout (seconds)" });
    fireEvent.change(timeoutInput, { target: { value: "17" } });
    await user.click(screen.getByRole("button", { name: "Discard" }));
    await user.click(within(await screen.findByRole("alertdialog")).getByRole("button", { name: "Discard" }));

    expect(timeoutInput).toHaveValue(5);
    expect(mockChatStreamingMutateAsync).not.toHaveBeenCalled();
  });

  it("offers to reset the timeout to the shipped default of 5 seconds without saving", async () => {
    const user = userEvent.setup();
    render(<AdminChatStreamingSettingsPage />);

    expect(screen.queryByRole("button", { name: "Reset to default" })).not.toBeInTheDocument();

    const timeoutInput = screen.getByRole("spinbutton", { name: "Abort Persistence Timeout (seconds)" });
    fireEvent.change(timeoutInput, { target: { value: "17" } });
    expect(await screen.findByText("Default: 5")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Reset to default" }));

    await waitFor(() => expect(timeoutInput).toHaveValue(5));
    expect(mockChatStreamingMutateAsync).not.toHaveBeenCalled();
  });
});

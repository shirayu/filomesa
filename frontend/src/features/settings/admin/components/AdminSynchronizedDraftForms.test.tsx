import { fireEvent } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import * as useSettingsModule from "@/hooks/resources/useSettings";
import { mockSystemSettingsResponse } from "@/test/utils/system-settings-fixture";
import { createMockMutationResult, render } from "@/test/utils/test-utils";
import { trustedDurationSeconds } from "@/types/semantic-types.gen";
import { AdminChatStreamingSettingsForm } from "./AdminChatStreamingSettingsForm";
import { AdminMaintenanceSettingsForm } from "./AdminMaintenanceSettingsForm";

const mocks = vi.hoisted(() => ({ mutateAsync: vi.fn() }));

vi.mock("@/hooks/resources/useSettings", () => ({
  useUpdateChatStreamingSettings: vi.fn(),
  useUpdateMaintenanceSettings: vi.fn(),
}));

describe("admin settings forms with synchronized drafts", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(useSettingsModule.useUpdateChatStreamingSettings).mockReturnValue(
      createMockMutationResult({ mutateAsync: mocks.mutateAsync }),
    );
    vi.mocked(useSettingsModule.useUpdateMaintenanceSettings).mockReturnValue(
      createMockMutationResult({ mutateAsync: mocks.mutateAsync }),
    );
  });

  it("keeps edited maintenance input and refreshes an untouched nested setting", () => {
    const initial = mockSystemSettingsResponse();
    const view = render(
      <AdminMaintenanceSettingsForm
        settings={initial}
        onEditSuccess={vi.fn()}
        setPageFormActions={vi.fn()}
        category="settings"
      />,
    );
    fireEvent.change(document.getElementById("cleanup_old_sessions.batch_limit")!, { target: { value: "55" } });

    const refreshed = mockSystemSettingsResponse();
    refreshed.maintenance.cleanup_old_sessions.retention_days = 91;
    view.rerender(
      <AdminMaintenanceSettingsForm
        settings={refreshed}
        onEditSuccess={vi.fn()}
        setPageFormActions={vi.fn()}
        category="settings"
      />,
    );

    expect(document.getElementById("cleanup_old_sessions.batch_limit")).toHaveValue(55);
    expect(document.getElementById("cleanup_old_sessions.retention_days")).toHaveValue(91);
  });

  it("keeps a chat-streaming edit when the saved value changes", () => {
    const initial = mockSystemSettingsResponse();
    const view = render(
      <AdminChatStreamingSettingsForm
        settings={initial}
        onEditSuccess={vi.fn()}
        setPageFormActions={vi.fn()}
        category="settings"
      />,
    );
    fireEvent.change(document.getElementById("abort_persist_timeout_seconds")!, {
      target: { value: "12" },
    });

    const refreshed = mockSystemSettingsResponse();
    refreshed.chat_streaming.abort_persist_timeout_seconds = trustedDurationSeconds(20);
    view.rerender(
      <AdminChatStreamingSettingsForm
        settings={refreshed}
        onEditSuccess={vi.fn()}
        setPageFormActions={vi.fn()}
        category="settings"
      />,
    );

    expect(document.getElementById("abort_persist_timeout_seconds")).toHaveValue(12);
  });
});

import { act, renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { buildMessageId, buildSessionId, buildUserId } from "@/test/utils/semantic-type-builders";
import { AUTH_STATUS } from "@/types/api/contracts.gen";
import type { Message } from "@/types/chat";
import { useChatExport } from "./useChatExport";

const mockUseUserSetting = vi.fn();
const mockUseAuth = vi.fn();
const mockUpdateSetting = vi.fn();
const mockExportChatSession = vi.fn();

vi.mock("@/hooks/auth/useAuth", () => ({
  useAuth: (...args: unknown[]) => mockUseAuth(...args),
}));

vi.mock("@/hooks/useUserSetting", () => ({
  useUserSetting: (...args: unknown[]) => mockUseUserSetting(...args),
}));

vi.mock("@/hooks/useSettingMutations", () => ({
  useSettingMutations: () => ({
    updateChatSetting: mockUpdateSetting,
  }),
}));

vi.mock("@/hooks/useNotifications", () => ({
  useNotificationActions: () => ({ notify: vi.fn() }),
}));

vi.mock("../sessions/chatSessionService", () => ({
  chatSessionService: {
    exportChatSession: (...args: unknown[]) => mockExportChatSession(...args),
    exportChatSessionToml: vi.fn(),
    exportChatSessionZip: vi.fn(),
  },
}));

const createMessage = (overrides?: Partial<Message>): Message => ({
  id: buildMessageId("msg-1"),
  role: "user",
  parts: [{ type: "text", text: "hello" }],
  session_id: null,
  user_id: buildUserId("user-1"),
  parent_chat_message_id: null,
  created_at: "2024-01-01T00:00:00.000Z",
  isStreaming: false,
  ...overrides,
});

type GenericSpy = ReturnType<typeof vi.spyOn<object, never>>;

describe("useChatExport expired session fallback", () => {
  const originalCreateElement = document.createElement.bind(document);
  let createdAnchor: HTMLAnchorElement | null = null;
  let clickSpy: GenericSpy;
  let createObjectURLSpy: GenericSpy;
  let revokeObjectURLSpy: GenericSpy;
  let createElementSpy: GenericSpy;

  beforeEach(() => {
    mockUseAuth.mockReturnValue({ authStatus: AUTH_STATUS.EXPIRED });
    mockUseUserSetting.mockReturnValue({
      setting: { settings: { chat: { export: { chat_export_format: "json" } } } },
    });
    mockExportChatSession.mockReset();
    mockUpdateSetting.mockReset();
    createdAnchor = null;
    createObjectURLSpy = vi.spyOn(URL, "createObjectURL");
    revokeObjectURLSpy = vi.spyOn(URL, "revokeObjectURL");
    clickSpy = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => undefined);
    createElementSpy = vi
      .spyOn(document, "createElement")
      .mockImplementation((tagName: string, options?: ElementCreationOptions) => {
        const element = originalCreateElement(tagName, options);
        if (tagName.toLowerCase() === "a" && element instanceof HTMLAnchorElement) {
          createdAnchor = element;
        }
        return element;
      });
  });

  afterEach(() => {
    createObjectURLSpy.mockRestore();
    revokeObjectURLSpy.mockRestore();
    createElementSpy.mockRestore();
    clickSpy.mockRestore();
  });

  it("uses the mounted snapshot fallback instead of the server API when the session is expired", async () => {
    let capturedBlob: Blob | null = null;
    createObjectURLSpy.mockImplementation((value: Blob | MediaSource) => {
      if (value instanceof Blob) {
        capturedBlob = value;
      }
      return "blob:expired-fallback";
    });
    revokeObjectURLSpy.mockImplementation(() => undefined);

    const { result } = renderHook(() => useChatExport());

    await act(async () => {
      await result.current.exportChat([createMessage()], buildSessionId("persisted-session"), "Expired title");
    });

    expect(mockExportChatSession).not.toHaveBeenCalled();
    expect(clickSpy).toHaveBeenCalled();
    expect(createdAnchor?.download ?? "").toMatch(/\.json$/);
    expect(capturedBlob).not.toBeNull();
    const body = await capturedBlob!.text();
    const parsed = JSON.parse(body);
    expect(parsed.session).toMatchObject({
      id: buildSessionId("persisted-session"),
      title: "Expired title",
      user_id: null,
    });
  });
});

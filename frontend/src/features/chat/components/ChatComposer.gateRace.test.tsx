import { fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { forwardRef } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import {
  closeSessionMutationGate,
  resetChatSaveCoordinatorForTest,
  SESSION_MUTATION_AVAILABILITY,
} from "@/features/chat/sessions/chatSaveCoordinator";
import { useSessionMutationAvailability } from "@/features/chat/sessions/useSessionMutationAvailability";
import { CHAT_BOUNDARY_KEYS } from "@/features/chat/shared/chatBoundaryKey";
import { buildMessageId, buildSessionId } from "@/test/utils/semantic-type-builders";
import type { ChatComposerProps } from "./ChatComposer";
import { ChatComposer } from "./ChatComposer";

vi.mock("@/components/ui/modal-activity", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/components/ui/modal-activity")>()),
  useModalActivity: () => ({ isModalActive: false }),
}));
vi.mock("@/features/chat/attachments/ImageDropProvider", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/features/chat/attachments/ImageDropProvider")>()),
  useImageDropTarget: () => ({ isTargeted: false, isAvailable: false }),
}));
vi.mock("@/features/chat/hooks/clientImageResizeStrategy", () => ({
  useClientImageResizeStrategy: () => undefined,
}));
vi.mock("@/features/chat/hooks/useComposerAttachments", () => ({
  useComposerAttachments: () => ({
    orderedAttachments: [],
    reorderAttachments: vi.fn(),
    addExistingMedia: vi.fn(),
    removeExistingMedia: vi.fn(),
    removeImage: vi.fn(),
    removeAudio: vi.fn(),
    retryImageUpload: vi.fn(),
    retryAudioUpload: vi.fn(),
    removeTextFile: vi.fn(),
    restoreTextFile: vi.fn(),
    editTextFile: vi.fn(),
    prepareSend: (content: string) => ({ content, attachmentParts: [] }),
    clearAll: vi.fn(),
    discardAll: vi.fn(),
    handleItems: vi.fn(),
    attachPastedText: vi.fn(),
    dropAvailability: { available: true },
    getPendingKeys: () => [],
    flushPendingDeleteKeys: vi.fn(),
  }),
}));
vi.mock("@/features/chat/hooks/useComposerTextHandlers", () => ({
  useComposerTextHandlers: () => ({ handlePasteText: vi.fn(), handleRestoreTextFile: vi.fn() }),
}));
vi.mock("@/features/chat/components/ComposerAttachmentPreviews", () => ({
  ComposerAttachmentPreviews: () => null,
}));
vi.mock("@/features/chat/components/ChatInput", () => ({
  ChatInput: forwardRef<
    HTMLTextAreaElement,
    { inputValue: string; onInputChange: (value: string) => void; onSendMessage: () => void; canSend?: boolean }
  >(({ inputValue, onInputChange, onSendMessage, canSend }, ref) => (
    <>
      <textarea
        ref={ref}
        aria-label="composer"
        value={inputValue}
        onChange={(event) => onInputChange(event.target.value)}
      />
      <button type="button" onClick={onSendMessage} disabled={canSend === false}>
        send
      </button>
    </>
  )),
}));
vi.mock("@/features/chat/components/ChatActions", () => ({ ChatActions: () => null }));
vi.mock("@/features/chat/import-export/useChatExportDropHandler", () => ({
  useChatExportDropHandler: () => ({
    pendingExportDrop: null,
    handleChatExportFileDrop: vi.fn(),
    clearPendingDrop: vi.fn(),
  }),
}));
vi.mock("@/hooks/useComposerDirty", () => ({
  useComposerDirty: () => ({ setDirty: vi.fn(), registerDraftDiscardHandler: vi.fn(() => vi.fn()) }),
}));
vi.mock("@/hooks/useTempChatReset", () => ({
  useTempChatReset: () => ({ registerResetHandler: vi.fn(() => vi.fn()) }),
}));
vi.mock("@/hooks/useUserSetting", () => ({
  useUserSetting: () => ({ setting: { settings: { chat: {}, attachments: {} } }, isLoading: false }),
}));

const messages = [
  {
    id: buildMessageId("visible-message"),
    role: "user" as const,
    parts: [{ type: "text" as const, text: "visible" }],
    session_id: null,
    user_id: null,
    parent_chat_message_id: null,
    created_at: "2026-08-11T00:00:00Z",
  },
];

/**
 * Mirrors the real wiring in useChatPageState.ts: `persistedMutationUnavailableReason` is derived
 * from `useSessionMutationAvailability`, a useSyncExternalStore subscription. `closeSessionMutationGate`
 * mutates the gate's backing Set synchronously (e.g. from a cross-tab hint or a 409 handler), but the
 * subscribed component's disabled-state DOM commit only happens on its next React render, so a click
 * that fires in that window still reaches `onSendMessage` with a stale (not-yet-disabled) render.
 */
const GateWiredComposer = ({
  sessionId,
  onSendMessage,
}: {
  sessionId: ReturnType<typeof buildSessionId>;
  onSendMessage: ChatComposerProps["commands"]["onSendMessage"];
}) => {
  const availability = useSessionMutationAvailability(sessionId);
  const props: ChatComposerProps = {
    identity: { userId: null, chatBoundaryKey: CHAT_BOUNDARY_KEYS.new },
    conversation: { messages, contextUsage: { status: "unknown", reasonKey: "windowUnknown" } },
    authoring: {
      selectedRole: "user",
      isLoading: false,
      onRoleChange: vi.fn(),
      persistedMutationUnavailableReason:
        availability === SESSION_MUTATION_AVAILABILITY.CANONICAL_UPDATE_REQUIRED ? "gate closed" : undefined,
    },
    commands: { onSendMessage, onStopMessage: vi.fn() },
    transfer: {},
  };
  return <ChatComposer {...props} />;
};

describe("ChatComposer gate-close/click timing race", () => {
  beforeEach(() => vi.clearAllMocks());
  afterEach(() => resetChatSaveCoordinatorForTest());

  it("still calls onSendMessage (whose admission gate returns the closed result) when the click fires before React commits the disabled state", async () => {
    const sessionId = buildSessionId("session-gate-race");
    const user = userEvent.setup();
    const onSendMessage = vi.fn();
    render(<GateWiredComposer sessionId={sessionId} onSendMessage={onSendMessage} />);

    await user.type(screen.getByRole("textbox", { name: "composer" }), "race draft");
    const sendButton = screen.getByRole("button", { name: "send" });
    expect(sendButton).not.toBeDisabled();

    // Deliberately not wrapped in act(): this reproduces closeGate being invoked from outside
    // React's control (cross-tab hint, 409, or visibility-recovery probe callback), which updates
    // the underlying Set synchronously without yet flushing a React re-render/DOM commit.
    closeSessionMutationGate(sessionId);

    // The DOM has not re-rendered yet, so disabled is still not reflected here.
    expect(sendButton).not.toBeDisabled();

    // Firing the click in this pre-commit window is the exact race the regression covers: the
    // click handler runs against the stale (not-yet-disabled) render.
    fireEvent.click(sendButton);

    expect(onSendMessage).toHaveBeenCalledWith("race draft", undefined, expect.any(Function));
    // The composer must not treat this like an admitted send: no clearing happened here, since
    // onSendMessage's onAdmitted callback (3rd arg) was not invoked by the caller in this test.
    expect(screen.getByRole("textbox", { name: "composer" })).toHaveValue("race draft");
  });
});

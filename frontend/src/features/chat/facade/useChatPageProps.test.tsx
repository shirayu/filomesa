import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { useEffect, useState } from "react";
import { describe, expect, it, vi } from "vitest";
import { useChatModelChoice } from "@/features/chat/decision/useChatModelChoice";
import { CHAT_BOUNDARY_KEYS } from "@/features/chat/shared/chatBoundaryKey";
import { TempChatSaveActionProvider, useTempChatSaveAction } from "@/hooks/useTempChatSaveAction";
import {
  buildMessageId,
  buildSessionId,
  buildSessionRevision,
  buildSettlementGeneration,
  buildUserId,
} from "@/test/utils/semantic-type-builders";
import type { Message } from "@/types/chat";
import type { SessionId } from "@/types/semantic-types.gen";
import { createChatPageStateFixture } from "./__tests__/chatPageStateFixture";
import type { PendingRemotePresentationApplyResult } from "./remotePresentationApply";
import { REMOTE_PRESENTATION_PROVENANCE } from "./remotePresentationContract";
import { useChatPageHandlers } from "./useChatPageHandlers";
import { useChatPageProps } from "./useChatPageProps";

vi.mock("@/features/chat/components/pageSections/ChatPageActions", () => ({
  useChatPageActions: () => ({
    exportChatHistory: vi.fn(),
    copyMessageContent: vi.fn(),
    copyBranchContent: vi.fn(),
  }),
}));

vi.mock("./useChatPageHandlers", () => ({
  useChatPageHandlers: () => ({}),
}));

vi.mock("@/features/chat/components/pageSections/props/useChatBranchNavigatorProps", () => ({
  useChatBranchNavigatorProps: () => ({}),
}));

vi.mock("@/features/chat/components/pageSections/props/useChatComposerProps", () => ({
  useChatComposerProps: () => ({}),
}));

vi.mock("@/features/chat/components/pageSections/props/useChatHeaderProps", () => ({
  useChatHeaderProps: ({ titleActions }: { titleActions: ReactNode }) => ({ titleControls: { titleActions } }),
}));

vi.mock("@/features/chat/components/pageSections/props/useChatMessageListProps", () => ({
  useChatMessageListProps: () => ({}),
}));

vi.mock("@/features/chat/components/pageSections/props/useChatSidebarProps", () => ({
  useChatSidebarProps: () => ({}),
}));

vi.mock("@/features/chat/sessions/useChatCrossTabGenerationHint", () => ({
  useChatCrossTabGenerationHint: () => ({ isRemoteGenerationActive: false }),
}));

const pendingSnapshot = {
  sessionId: buildSessionId("page-props-pending"),
  identity: {
    session: buildSessionId("page-props-pending"),
    revision: buildSessionRevision(2),
    settlementGeneration: buildSettlementGeneration(2),
    selection: { kind: "empty" as const },
  },
  latestLeafId: buildMessageId("page-props-leaf"),
  provenance: REMOTE_PRESENTATION_PROVENANCE.unknown,
  displayHint: { kind: "generic" as const },
};

const newerPendingSnapshot = {
  ...pendingSnapshot,
  identity: {
    ...pendingSnapshot.identity,
    revision: buildSessionRevision(3),
    settlementGeneration: buildSettlementGeneration(3),
  },
  latestLeafId: buildMessageId("page-props-newer-leaf"),
};

interface NoticeHarnessProps {
  onApply: () => Promise<PendingRemotePresentationApplyResult>;
  clearPendingOnApply?: boolean;
  nextPendingSnapshot?: typeof pendingSnapshot;
}

const NoticeHarness = ({ onApply, clearPendingOnApply = false, nextPendingSnapshot }: NoticeHarnessProps) => {
  const [hasPending, setHasPending] = useState(true);
  const [activePendingSnapshot, setActivePendingSnapshot] = useState(pendingSnapshot);
  const [fixture] = useState(createChatPageStateFixture);
  const applyPendingRemoteChange = async () => {
    const result = await onApply();
    if (nextPendingSnapshot) setActivePendingSnapshot(nextPendingSnapshot);
    if (clearPendingOnApply) setHasPending(false);
    return result;
  };
  const state = {
    ...fixture,
    meta: {
      ...fixture.meta,
      pendingRemotePresentation: {
        ...fixture.meta.pendingRemotePresentation,
        pendingSnapshot: hasPending ? activePendingSnapshot : null,
      },
    },
    session: { ...fixture.session, applyPendingRemoteChange },
  };

  const handlers = useChatPageHandlers(state);
  const choice = useChatModelChoice({
    boundaryKey: CHAT_BOUNDARY_KEYS.new,
    isTempMode: false,
    allMessages: [],
    branchMessages: [],
    contentReady: true,
    chatModels: [],
    decisionModels: [],
    selectedChatModel: null,
    selectChatModel: vi.fn(),
    moveToNewConversation: vi.fn(),
  });
  const props = useChatPageProps(state, handlers, choice);
  return props.composerNotice;
};

describe("useChatPageProps remote change notice", () => {
  it("connects the lifecycle result and removes the notice when the parent converges", async () => {
    const onApply = vi.fn().mockResolvedValue({ status: "applied" } satisfies PendingRemotePresentationApplyResult);
    render(<NoticeHarness onApply={onApply} clearPendingOnApply />);

    fireEvent.click(screen.getByRole("button", { name: "Show update" }));

    await waitFor(() => expect(screen.queryByTestId("remote-change-indicator")).not.toBeInTheDocument());
    expect(onApply).toHaveBeenCalledTimes(1);
  });

  it("keeps the pending notice available for a failed lifecycle result", async () => {
    const onApply = vi.fn().mockResolvedValue({ status: "failed" } satisfies PendingRemotePresentationApplyResult);
    render(<NoticeHarness onApply={onApply} />);

    fireEvent.click(screen.getByRole("button", { name: "Show update" }));

    await waitFor(() => {
      expect(screen.getByTestId("remote-change-indicator")).toHaveTextContent("Couldn't load chat update");
      expect(screen.getByRole("button", { name: "Try again" })).toBeInTheDocument();
    });
    expect(onApply).toHaveBeenCalledTimes(1);
  });

  it("restarts the notice when a newer pending snapshot arrives during apply", async () => {
    let resolveApply: (result: PendingRemotePresentationApplyResult) => void = () => undefined;
    const onApply = vi
      .fn()
      .mockImplementationOnce(
        () =>
          new Promise<PendingRemotePresentationApplyResult>((resolve) => {
            resolveApply = resolve;
          }),
      )
      .mockResolvedValue({ status: "applied" } satisfies PendingRemotePresentationApplyResult);
    render(<NoticeHarness onApply={onApply} nextPendingSnapshot={newerPendingSnapshot} />);

    fireEvent.click(screen.getByRole("button", { name: "Show update" }));
    expect(screen.getByRole("button", { name: "Applying chat update" })).toBeDisabled();

    resolveApply({ status: "applied" });

    await waitFor(() => expect(screen.getByRole("button", { name: "Show update" })).toBeInTheDocument());
    expect(screen.getByTestId("remote-change-indicator")).not.toHaveTextContent("Chat update applied");

    fireEvent.click(screen.getByRole("button", { name: "Show update" }));
    await waitFor(() => expect(onApply).toHaveBeenCalledTimes(2));
  });
});

const TitleActionsHarness = ({ sessionId, allMessages = [] }: { sessionId?: SessionId; allMessages?: Message[] }) => {
  const [fixture] = useState(createChatPageStateFixture);
  const state = {
    ...fixture,
    session: { ...fixture.session, currentSessionId: sessionId },
    chat: { ...fixture.chat, data: { ...fixture.chat.data, allMessages } },
  };
  const handlers = useChatPageHandlers(state);
  const choice = useChatModelChoice({
    boundaryKey: CHAT_BOUNDARY_KEYS.new,
    isTempMode: false,
    allMessages: [],
    branchMessages: [],
    contentReady: true,
    chatModels: [],
    decisionModels: [],
    selectedChatModel: null,
    selectChatModel: vi.fn(),
    moveToNewConversation: vi.fn(),
  });
  const props = useChatPageProps(state, handlers, choice);
  return <>{props.headerProps.titleControls.titleActions}</>;
};

describe("useChatPageProps titleActions", () => {
  it("reaches the temp-chat save action from the chat header title actions, independent of the sidebar drawer", async () => {
    render(
      <TempChatSaveActionProvider>
        <SaveActionVisible />
        <TitleActionsHarness />
      </TempChatSaveActionProvider>,
    );

    expect((await screen.findAllByTitle("Save to Chat")).length).toBeGreaterThan(0);
  });

  it("counts a failure outside the visible branch in the session information", async () => {
    const sessionId = buildSessionId("page-props-info");
    const failed: Message = {
      id: buildMessageId("page-props-failed"),
      session_id: sessionId,
      user_id: buildUserId("page-props-user"),
      parent_chat_message_id: null,
      role: "assistant",
      parts: [],
      created_at: "2026-12-24T00:00:00Z",
      generation_result: { failure: { source: "server_observed" } },
    };
    render(
      <TempChatSaveActionProvider>
        <TitleActionsHarness sessionId={sessionId} allMessages={[failed]} />
      </TempChatSaveActionProvider>,
    );

    fireEvent.click(screen.getByTestId("session-info-trigger"));
    expect(screen.getByTestId("session-info-failure-count")).toHaveTextContent(/^1$/);
  });

  it("offers no session information before a session exists", () => {
    render(
      <TempChatSaveActionProvider>
        <TitleActionsHarness />
      </TempChatSaveActionProvider>,
    );

    expect(screen.queryByTestId("session-info-trigger")).not.toBeInTheDocument();
  });
});

const SaveActionVisible = () => {
  const { setSaveAction } = useTempChatSaveAction();
  useEffect(() => {
    // biome-ignore lint/nursery/useReactCompiler: publishes form actions to the page header context, an external store for this component
    setSaveAction({ isVisible: true, isDisabled: false, isSaving: false, onSave: vi.fn() });
  }, [setSaveAction]);
  return null;
};

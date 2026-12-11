import type { ReactNode } from "react";
import type { WorkflowDefinition } from "@/features/chat/automation/types";
import { InlineTitleEditor } from "@/features/chat/sessions/InlineTitleEditor";
import type { SessionDepartureCommand } from "@/features/chat/sessions/sessionDeparture";
import type { ModelCapabilities } from "@/types/api/types.gen";
import type { Message } from "@/types/chat";
import type { SessionId, WireModelId } from "@/types/semantic-types.gen";

interface SessionInfo {
  title?: string | null;
  created_at?: string | null;
  last_activity?: string | null;
}

export interface TitleEditorIdentityProps {
  sessionId?: SessionId;
  sessionInfo?: SessionInfo | null;
  isTempMode: boolean;
  tempChatTitle: string | null;
  fallbackTitle: string;
}

export interface TitleEditorInputsProps {
  canSendMessage: boolean;
  selectedModelForTitle: WireModelId | null;
  modelCapabilities?: ModelCapabilities;
  messages: Message[];
  automationWorkflows: readonly WorkflowDefinition[];
  persistedMutationUnavailableReason?: string;
  autoTitleGeneration?: { isGenerating: boolean; stop: () => void };
}

type TitleEditorSectionProps = {
  titleIdentity: TitleEditorIdentityProps;
  titleEditorInputs: TitleEditorInputsProps;
  titleActions?: ReactNode;
  onDeleteSession?: SessionDepartureCommand;
  onTempChatTitleChange: (title: string | null) => void;
  renderBranchControls: () => ReactNode;
  t: (key: string) => string;
};

export const TitleEditorSection = ({
  titleIdentity,
  titleEditorInputs,
  titleActions,
  onDeleteSession,
  onTempChatTitleChange,
  renderBranchControls,
  t,
}: TitleEditorSectionProps) => {
  const { sessionId, sessionInfo, isTempMode, tempChatTitle, fallbackTitle } = titleIdentity;
  const {
    canSendMessage,
    selectedModelForTitle,
    modelCapabilities,
    messages,
    automationWorkflows,
    persistedMutationUnavailableReason,
    autoTitleGeneration,
  } = titleEditorInputs;
  const titleEditor = (() => {
    if (sessionId && sessionInfo) {
      return (
        <InlineTitleEditor
          title={{ currentTitle: sessionInfo.title ?? null, fallbackTitle }}
          context={{
            sessionId,
            canSendMessage,
            selectedModel: selectedModelForTitle,
            modelCapabilities,
            persistedMutationUnavailableReason,
          }}
          generation={{ messages, automationWorkflows, autoTitle: autoTitleGeneration }}
          actions={{ onDelete: onDeleteSession }}
        />
      );
    }

    if (isTempMode && !sessionId && (messages.length > 0 || Boolean(tempChatTitle))) {
      return (
        <InlineTitleEditor
          title={{ currentTitle: tempChatTitle, fallbackTitle: t("chat.actions.newTempChat") }}
          context={{
            canSendMessage,
            selectedModel: selectedModelForTitle,
            modelCapabilities,
            isTempMode: true,
            persistedMutationUnavailableReason,
          }}
          generation={{ messages, automationWorkflows, autoTitle: autoTitleGeneration }}
          actions={{ onTitleChange: onTempChatTitleChange }}
        />
      );
    }

    return null;
  })();

  const showTitleActionsWithoutEditor = Boolean(sessionId && messages.length > 0 && titleActions);

  if (!titleEditor && !showTitleActionsWithoutEditor) {
    return null;
  }

  return (
    <div className="flex min-w-0 items-center gap-1">
      {titleEditor}
      <div className="flex shrink-0 items-center gap-1">
        {titleEditor ? <div className="flex gap-1">{renderBranchControls()}</div> : null}
        {showTitleActionsWithoutEditor || titleEditor ? titleActions : null}
      </div>
    </div>
  );
};

export const getFallbackTitle = (
  sessionInfo: SessionInfo | null | undefined,
  formatDisplay: (date: string) => string,
  untitledText: string,
): string => {
  const fallbackTitleSource = sessionInfo?.last_activity || sessionInfo?.created_at || undefined;
  return fallbackTitleSource ? formatDisplay(fallbackTitleSource) : untitledText;
};

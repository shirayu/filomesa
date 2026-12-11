import type { ReactNode, RefObject } from "react";
import { ImageDropProvider } from "@/features/chat/attachments/ImageDropProvider";
import type { WorkflowUiActionEventInput } from "@/features/chat/automation/events";
import type { WorkflowInteractionState } from "@/features/chat/automation/runtime";
import { ChatComposer, type ChatComposerHandle, type ChatComposerProps } from "@/features/chat/components/ChatComposer";
import { ChatLayout } from "@/features/chat/components/layout/ChatLayout";
import { WorkflowInteractionBar } from "@/features/chat/components/workflow/WorkflowInteractionBar";
import { ChatHeaderSection, type ChatHeaderSectionProps } from "./ChatHeaderSection";
import { ChatMessageListSection, type ChatMessageListSectionProps } from "./ChatMessageListSection";
import { ChatSidebarSection, type ChatSidebarSectionProps } from "./ChatSidebarSection";

export type ChatComposerSectionProps = ChatComposerProps;

export interface ChatComposerSlotProps {
  composerProps: ChatComposerSectionProps;
  composerRef?: RefObject<ChatComposerHandle | null>;
  notice?: ReactNode;
}

export interface ChatWorkflowInteractionsProps {
  workflowInteractions?: WorkflowInteractionState[];
  onWorkflowUiAction?: (
    actionPayload: Omit<WorkflowUiActionEventInput, "session_id" | "selectedModel" | "chatParams" | "chatPromptConfig">,
  ) => void | Promise<void>;
}

type ChatLayoutSectionProps = {
  headerProps: ChatHeaderSectionProps;
  messageListProps: ChatMessageListSectionProps;
  sidebarProps: ChatSidebarSectionProps;
  composer: ChatComposerSlotProps;
  workflow: ChatWorkflowInteractionsProps;
  floatingElements?: ReactNode;
};

export const ChatLayoutSection = ({
  headerProps,
  messageListProps,
  composer,
  sidebarProps,
  workflow,
  floatingElements,
}: ChatLayoutSectionProps) => {
  const { composerProps, composerRef, notice } = composer;
  const { workflowInteractions = [], onWorkflowUiAction } = workflow;

  return (
    <ImageDropProvider>
      <ChatLayout
        header={<ChatHeaderSection {...headerProps} />}
        messageList={<ChatMessageListSection {...messageListProps} />}
        workflowInteractionBar={
          onWorkflowUiAction && workflowInteractions.length > 0 ? (
            <WorkflowInteractionBar
              interactions={workflowInteractions}
              onAction={(workflowId, interaction, eventKind, value) => {
                void onWorkflowUiAction({
                  workflow_id: workflowId,
                  interaction_id: interaction.interaction_id,
                  interaction_kind: interaction.interaction_kind,
                  component: interaction.component,
                  event_kind: eventKind,
                  value: value ?? null,
                  payload_data: interaction.payload ?? null,
                  clear_on_action: interaction.clear_on_action ?? true,
                });
              }}
              disabled={composerProps.authoring.isLoading}
            />
          ) : undefined
        }
        floatingElements={floatingElements}
        composer={{ content: <ChatComposer ref={composerRef} {...composerProps} />, notice }}
        parametersPanelPinned={sidebarProps.isPinned ?? true}
        parametersPanel={<ChatSidebarSection {...sidebarProps} />}
      />
    </ImageDropProvider>
  );
};

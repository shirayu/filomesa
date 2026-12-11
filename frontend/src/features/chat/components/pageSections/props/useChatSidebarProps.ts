import { useCallback, useMemo } from "react";
import type { ChatSidebarSectionProps } from "@/features/chat/components/pageSections/ChatSidebarSection";
import type { useChatPageState } from "@/features/chat/facade/useChatPageState";
import type { MessageId } from "@/types/semantic-types.gen";

type ChatPageState = ReturnType<typeof useChatPageState>;

type UseChatSidebarPropsParams = {
  state: ChatPageState;
};

export const useChatSidebarProps = ({ state }: UseChatSidebarPropsParams): ChatSidebarSectionProps => {
  const {
    ui: {
      isParametersSidebarOpen,
      setIsParametersSidebarOpen,
      isParametersSidebarPeekOpen,
      setIsParametersSidebarPeekOpen,
    },
    session: { sessionId, isTempMode },
    chat: {
      data: { messages: activeBranchMessages, chatTree, activeMessageId },
    },
    params: { workflowManager, activityLogs, clearActivityLogs },
    helpers: { mergeChatParams },
  } = state;

  const handleJumpToMessage = useCallback(
    (messageId: MessageId) => {
      mergeChatParams({ messageId });
    },
    [mergeChatParams],
  );

  return useMemo(
    () => ({
      className: "h-full",
      isPinned: isParametersSidebarOpen ?? true,
      onPinnedChange: setIsParametersSidebarOpen,
      isPeekOpen: isParametersSidebarPeekOpen,
      onPeekOpenChange: setIsParametersSidebarPeekOpen,
      tabs: {
        workflow: {
          workflows: workflowManager.workflows,
          invalidWorkflows: workflowManager.invalidWorkflows,
          canManage: workflowManager.canManage,
          createWorkflow: workflowManager.createManagedWorkflow,
          updateWorkflow: workflowManager.updateManagedWorkflow,
          deleteWorkflow: workflowManager.deleteManagedWorkflow,
          setWorkflowEnabled: workflowManager.setManagedWorkflowEnabled,
          reloadWorkflows: workflowManager.reloadWorkflows,
          getWorkflowRevision: workflowManager.getWorkflowRevision,
        },
        activity: {
          logs: activityLogs,
          clearLogs: clearActivityLogs,
          sessionId: sessionId ?? null,
          isTempMode,
        },
        execution: {
          sessionId: sessionId ?? null,
          isTempMode,
        },
        outline: {
          messages: activeBranchMessages,
          chatTree,
          activeMessageId,
          onJumpToMessage: handleJumpToMessage,
        },
      },
    }),
    [
      isParametersSidebarOpen,
      setIsParametersSidebarOpen,
      isParametersSidebarPeekOpen,
      setIsParametersSidebarPeekOpen,
      workflowManager,
      activityLogs,
      clearActivityLogs,
      sessionId,
      isTempMode,
      activeBranchMessages,
      chatTree,
      activeMessageId,
      handleJumpToMessage,
    ],
  );
};

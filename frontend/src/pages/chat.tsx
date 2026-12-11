import { useMemo } from "react";
import { DetailPageTemplate } from "@/components/layout/page-templates";
import { ChatLayoutSection } from "@/features/chat/components/pageSections/ChatLayoutSection";
import { CHAT_SESSION_PRESENTATION_STATUS, useChatPageFacade } from "@/features/chat/facade";
import { ChatNotificationScopeLifecycle } from "@/features/notifications/chatNotificationScope";
import { useMobileShellLabel } from "@/hooks/useMobileShellLabel";
import { usePageTitle } from "@/hooks/usePageTitle";

const ChatPageContent = () => {
  const {
    presentationStatus,
    isSwitchIndicatorTextVisible,
    loadingLabel,
    pageTitle,
    layoutProps,
    workflowInteractions,
    handleWorkflowUiAction,
  } = useChatPageFacade();
  usePageTitle(pageTitle);
  useMobileShellLabel(pageTitle);

  // The opaque safety board is a strict function of presentationStatus (it must never show a
  // previous session's messages); the "Loading..." text inside it is a separate, debounced concern
  // (see useSwitchIndicatorVisible) so a cache-hit or fast switch never flashes the text.
  const messageListProps = useMemo(
    () => ({
      ...layoutProps.messageListProps,
      switchIndicator:
        presentationStatus === CHAT_SESSION_PRESENTATION_STATUS.loading
          ? { label: isSwitchIndicatorTextVisible ? loadingLabel : undefined }
          : undefined,
    }),
    [layoutProps.messageListProps, presentationStatus, isSwitchIndicatorTextVisible, loadingLabel],
  );

  return (
    <ChatLayoutSection
      headerProps={layoutProps.headerProps}
      messageListProps={messageListProps}
      composer={{
        composerProps: layoutProps.composerProps,
        composerRef: layoutProps.composerRef,
        notice: layoutProps.composerNotice,
      }}
      sidebarProps={layoutProps.sidebarProps}
      workflow={{ workflowInteractions, onWorkflowUiAction: handleWorkflowUiAction }}
      floatingElements={layoutProps.floatingElements}
    />
  );
};

export const ChatPage = () => (
  <DetailPageTemplate variant="bare">
    <ChatNotificationScopeLifecycle>
      <ChatPageContent />
    </ChatNotificationScopeLifecycle>
  </DetailPageTemplate>
);

import { useChatKeyboardShortcuts } from "@/features/chat/hooks";

interface ChatPageControls {
  focusTextarea: () => void;
  toggleModelSelect: () => void;
  toggleSendRole: () => void;
}

interface UseChatPageKeyboardShortcutsOptions {
  isLoading: boolean;
  controls: ChatPageControls;
  stopMessage: () => void;
  scrollToLatest: () => void;
  jumpToPreviousMessage: () => void;
  jumpToNextMessage: () => void;
  openMessageNavigation: () => void;
  openMessageSearch: () => void;
}

export const useChatPageKeyboardShortcuts = ({
  isLoading,
  controls,
  stopMessage,
  scrollToLatest,
  jumpToPreviousMessage,
  jumpToNextMessage,
  openMessageNavigation,
  openMessageSearch,
}: UseChatPageKeyboardShortcutsOptions): void => {
  useChatKeyboardShortcuts({
    isLoading,
    focusInput: controls.focusTextarea,
    stopMessage,
    toggleSendRole: controls.toggleSendRole,
    scrollToLatest,
    toggleModelSelect: controls.toggleModelSelect,
    jumpToPreviousMessage,
    jumpToNextMessage,
    openMessageNavigation,
    openMessageSearch,
  });
};

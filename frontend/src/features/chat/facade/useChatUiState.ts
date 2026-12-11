import { useCallback, useRef, useState } from "react";
import { MEDIA_QUERIES } from "@/constants/breakpoints";
import { STORAGE_KEYS } from "@/constants/cache";
import type { VisibleMessageRange } from "@/features/chat/messages/display/MessageList/useVisibleMessageRange";
import type { ChatAuthoringMode } from "@/features/chat/shared/roles";
import { useLocalStorage } from "@/hooks/useLocalStorage";
import { getMediaQueryMatches } from "@/hooks/useMediaQuery";
import { parseStoredBoolean } from "@/services/storage";
import { MESSAGE_ROLE } from "@/types/api/contracts.gen";
import { useChatFollowStateRef } from "./useChatFollowStateRef";
import { useChatScrollHelpers } from "./useChatScrollHelpers";

export const useChatUiState = () => {
  const [memoEditorOpen, setMemoEditorOpen] = useState(false);
  const [selectedRole, setSelectedRole] = useState<ChatAuthoringMode>(MESSAGE_ROLE.USER);
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const {
    registerScrollToLatest,
    scrollToLatest,
    registerRelativeNavigation,
    jumpToPreviousMessage,
    jumpToNextMessage,
    registerMessageNavigationOpen,
    openMessageNavigation,
    registerMessageSearchOpen,
    openMessageSearch,
  } = useChatScrollHelpers();
  const { isFollowingRef, onFollowStateChange } = useChatFollowStateRef();
  const [isParametersSidebarOpen, setIsParametersSidebarOpen] = useLocalStorage<boolean>({
    key: STORAGE_KEYS.WORKFLOW_PANEL_OPEN,
    defaultValue: getMediaQueryMatches(MEDIA_QUERIES.lg, true),
    deserializer: parseStoredBoolean,
  });
  const [isParametersSidebarPeekOpen, setIsParametersSidebarPeekOpen] = useState(false);
  const [visibleMessageRange, setVisibleMessageRange] = useState<VisibleMessageRange | null>(null);
  const isBranchNavigatorOpenRef = useRef(false);
  const onBranchNavigatorOpenChange = useCallback((open: boolean) => {
    isBranchNavigatorOpenRef.current = open;
    if (!open) setVisibleMessageRange(null);
  }, []);
  const onVisibleMessageRangeChange = useCallback((range: VisibleMessageRange | null) => {
    if (!isBranchNavigatorOpenRef.current) return;
    setVisibleMessageRange(range);
  }, []);

  return {
    memoEditorOpen,
    setMemoEditorOpen,
    selectedRole,
    setSelectedRole,
    textareaRef,
    registerScrollToLatest,
    scrollToLatest,
    registerRelativeNavigation,
    jumpToPreviousMessage,
    jumpToNextMessage,
    registerMessageNavigationOpen,
    openMessageNavigation,
    registerMessageSearchOpen,
    openMessageSearch,
    isParametersSidebarOpen,
    setIsParametersSidebarOpen,
    isParametersSidebarPeekOpen,
    setIsParametersSidebarPeekOpen,
    isFollowingRef,
    onFollowStateChange,
    visibleMessageRange,
    onVisibleMessageRangeChange,
    onBranchNavigatorOpenChange,
  };
};

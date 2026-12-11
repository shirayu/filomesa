import { useCallback, useRef } from "react";
import type { MessageListRelativeNavigation } from "@/features/chat/messages/display/MessageList/MessageList.types";

export const useChatScrollHelpers = () => {
  const scrollToLatestRef = useRef<(() => void) | null>(null);
  const relativeNavigationRef = useRef<MessageListRelativeNavigation | null>(null);
  const messageNavigationOpenRef = useRef<(() => void) | null>(null);
  const messageSearchOpenRef = useRef<(() => void) | null>(null);

  const registerScrollToLatest = useCallback((handler: () => void) => {
    scrollToLatestRef.current = handler;
  }, []);

  const scrollToLatest = useCallback(() => {
    scrollToLatestRef.current?.();
  }, []);

  const registerRelativeNavigation = useCallback((navigation: MessageListRelativeNavigation) => {
    relativeNavigationRef.current = navigation;
  }, []);

  const jumpToPreviousMessage = useCallback(() => {
    relativeNavigationRef.current?.jumpToPreviousMessage();
  }, []);

  const jumpToNextMessage = useCallback(() => {
    relativeNavigationRef.current?.jumpToNextMessage();
  }, []);

  const registerMessageNavigationOpen = useCallback((open: (() => void) | null) => {
    messageNavigationOpenRef.current = open;
  }, []);

  const openMessageNavigation = useCallback(() => {
    messageNavigationOpenRef.current?.();
  }, []);

  const registerMessageSearchOpen = useCallback((open: (() => void) | null) => {
    messageSearchOpenRef.current = open;
  }, []);

  const openMessageSearch = useCallback(() => {
    messageSearchOpenRef.current?.();
  }, []);

  return {
    registerScrollToLatest,
    scrollToLatest,
    registerRelativeNavigation,
    jumpToPreviousMessage,
    jumpToNextMessage,
    registerMessageNavigationOpen,
    openMessageNavigation,
    registerMessageSearchOpen,
    openMessageSearch,
  };
};

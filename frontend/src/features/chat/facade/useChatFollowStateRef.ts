import { useCallback, useRef } from "react";

/**
 * Mirrors MessageList's scroll-follow state (owned by `useMessageScroll`, several component-tree
 * levels below page effects) into a ref page-level effects can read synchronously. Read-only for
 * effects: the ref is written exclusively by MessageList's `onFollowStateChange` callback, never
 * by presentation logic, so scroll ownership stays with the scroll hook.
 */
export const useChatFollowStateRef = () => {
  const isFollowingRef = useRef(true);

  const onFollowStateChange = useCallback((isFollowing: boolean) => {
    isFollowingRef.current = isFollowing;
  }, []);

  return { isFollowingRef, onFollowStateChange };
};

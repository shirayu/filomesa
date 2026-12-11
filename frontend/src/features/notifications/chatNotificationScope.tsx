import { createContext, type ReactNode, useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";
import { useParams } from "react-router";
import { v4 as uuidv4 } from "uuid";
import { useSafeSearchParams } from "@/hooks/useSafeSearchParams";
import { useTempChatReset } from "@/hooks/useTempChatReset";
import type { ChatNotificationScope } from "@/types/notifications";
import { parseChatNotificationScopeId, parseSessionId } from "@/types/semantic-types.gen";
import { useOptionalNotificationActions } from "./NotificationProvider";

const ChatNotificationScopeContext = createContext<ChatNotificationScope | undefined>(undefined);

const ChatNotificationScopeProvider = ({
  scope,
  children,
}: {
  scope: ChatNotificationScope | undefined;
  children: ReactNode;
}) => <ChatNotificationScopeContext.Provider value={scope}>{children}</ChatNotificationScopeContext.Provider>;

export const useChatNotificationScope = (): ChatNotificationScope | undefined =>
  useContext(ChatNotificationScopeContext);

/** Owns chat route scope capture and registers explicit tempchat reset cleanup. */
export const ChatNotificationScopeLifecycle = ({ children }: { children: ReactNode }) => {
  const routeParams = useParams<{ id: string }>();
  const [searchParams] = useSafeSearchParams();
  const { registerResetHandler } = useTempChatReset();
  const actions = useOptionalNotificationActions();
  const [temporaryScope, setTemporaryScope] = useState(() => parseChatNotificationScopeId(uuidv4()));
  const pendingDeactivationRef = useRef<Map<string, { cancelled: boolean }>>(new Map());
  const sessionId = useMemo(() => (routeParams.id ? parseSessionId(routeParams.id) : undefined), [routeParams.id]);
  const isTemporary = searchParams.get("temp") === "true" && sessionId === undefined;
  const scope = isTemporary ? temporaryScope : sessionId;
  const cleanupTemporaryScope = useCallback(
    (scopeToCleanup: ChatNotificationScope) => actions?.deactivateScope(scopeToCleanup),
    [actions],
  );

  useEffect(() => {
    if (!actions || scope === undefined) {
      return undefined;
    }

    const scopeKey = String(scope);
    const pendingDeactivation = pendingDeactivationRef.current.get(scopeKey);
    if (pendingDeactivation) {
      pendingDeactivation.cancelled = true;
      pendingDeactivationRef.current.delete(scopeKey);
    }
    actions.activateScope(scope, isTemporary ? "temporary" : "session");
    const leave = () => cleanupTemporaryScope(scope);
    const unregister = isTemporary
      ? registerResetHandler(() => {
          leave();
          setTemporaryScope(parseChatNotificationScopeId(uuidv4()));
        })
      : undefined;
    return () => {
      unregister?.();
      const pending = { cancelled: false };
      pendingDeactivationRef.current.set(scopeKey, pending);
      queueMicrotask(() => {
        if (pending.cancelled) return;
        pendingDeactivationRef.current.delete(scopeKey);
        leave();
      });
    };
  }, [actions, cleanupTemporaryScope, isTemporary, registerResetHandler, scope]);

  return <ChatNotificationScopeProvider scope={scope}>{children}</ChatNotificationScopeProvider>;
};

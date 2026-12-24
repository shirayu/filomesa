import type { PointerEvent as ReactPointerEvent } from "react";
import { startTransition, useCallback, useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import type { ActivityLogEntry } from "@/features/chat/activityLog/types";
import type { WorkflowDefinition } from "@/features/chat/automation/types";
import type { InvalidWorkflowRecord } from "@/features/chat/automation/usecases";
import { useAdjustStateOnChange } from "@/hooks/useAdjustStateOnChange";
import type { MobileParametersTab } from "@/hooks/useMobileParameters";
import { cn } from "@/lib/utils";
import type { ChatTree, Message } from "@/types/chat";
import type { MessageId, SessionId, WorkflowId } from "@/types/semantic-types.gen";
import { ParametersSidebarContent } from "../sidebar/ParametersSidebarContent";

const SIDEBAR_IDLE_MOUNT_FALLBACK_MS = 120;

export type ParametersWorkflowTabContract = {
  workflows?: WorkflowDefinition[];
  invalidWorkflows?: InvalidWorkflowRecord[];
  canManage?: boolean;
  createWorkflow?: (input: unknown) => Promise<WorkflowDefinition>;
  updateWorkflow?: (workflowId: WorkflowId, input: unknown) => Promise<WorkflowDefinition>;
  deleteWorkflow?: (workflowId: WorkflowId) => Promise<void>;
  setWorkflowEnabled?: (workflowId: WorkflowId, enabled: boolean) => Promise<WorkflowDefinition>;
  reloadWorkflows?: () => Promise<void>;
  getWorkflowRevision?: (workflowId: WorkflowId) => string | null;
};

export type ParametersActivityTabContract = {
  logs?: ActivityLogEntry[];
  clearLogs?: () => void;
  sessionId?: SessionId | null;
  isTempMode?: boolean;
};

export type ParametersExecutionTabContract = {
  sessionId?: SessionId | null;
  isTempMode?: boolean;
};

export type ParametersOutlineTabContract = {
  messages: Message[];
  chatTree: ChatTree;
  activeMessageId: MessageId | null;
  onJumpToMessage: (messageId: MessageId) => void;
};

export type ParametersPanelTabs = {
  workflow?: ParametersWorkflowTabContract;
  activity?: ParametersActivityTabContract;
  execution?: ParametersExecutionTabContract;
  outline?: ParametersOutlineTabContract;
};

export type ParametersPanelProps = {
  isPinned?: boolean;
  onPinnedChange?: (pinned: boolean) => void;
  isPeekOpen?: boolean;
  onPeekOpenChange?: (peekOpen: boolean) => void;
  defaultTab?: MobileParametersTab;
  tabs?: ParametersPanelTabs;
  className?: string;
};

export const ParametersPanel = ({
  className,
  isPinned = true,
  onPinnedChange,
  isPeekOpen = false,
  onPeekOpenChange,
  defaultTab = "workflows",
  tabs,
}: ParametersPanelProps) => {
  const { t } = useTranslation();
  const contentVisible = isPinned || isPeekOpen;
  const [isContentReady, setIsContentReady] = useState(false);
  useAdjustStateOnChange(contentVisible, () => {
    if (!contentVisible) setIsContentReady(false);
  });
  const idleCallbackIdRef = useRef<number | null>(null);
  const timeoutIdRef = useRef<number | null>(null);
  const openOverlaysRef = useRef(new Set<string>());
  const suppressedPeekLeaveRef = useRef(false);
  const previousPanelStateRef = useRef({ isPinned, isPeekOpen });

  const handleOverlayOpenChange = useCallback(
    (overlayKey: string, open: boolean) => {
      const wasOpen = openOverlaysRef.current.has(overlayKey);
      if (wasOpen === open) return;
      if (open) {
        openOverlaysRef.current.add(overlayKey);
        return;
      }
      openOverlaysRef.current.delete(overlayKey);
      if (openOverlaysRef.current.size === 0 && suppressedPeekLeaveRef.current) {
        suppressedPeekLeaveRef.current = false;
        if (!isPinned) onPeekOpenChange?.(false);
      }
    },
    [isPinned, onPeekOpenChange],
  );

  useEffect(() => {
    const previous = previousPanelStateRef.current;
    if (previous.isPinned !== isPinned || previous.isPeekOpen !== isPeekOpen) {
      openOverlaysRef.current.clear();
      suppressedPeekLeaveRef.current = false;
      previousPanelStateRef.current = { isPinned, isPeekOpen };
    }
  });

  useEffect(() => {
    if (idleCallbackIdRef.current !== null && typeof window.cancelIdleCallback === "function") {
      window.cancelIdleCallback(idleCallbackIdRef.current);
      idleCallbackIdRef.current = null;
    }
    if (timeoutIdRef.current !== null) {
      window.clearTimeout(timeoutIdRef.current);
      timeoutIdRef.current = null;
    }

    if (!contentVisible) return;

    const markContentReady = () => {
      startTransition(() => {
        setIsContentReady(true);
      });
    };

    if (typeof window.requestIdleCallback === "function") {
      idleCallbackIdRef.current = window.requestIdleCallback(
        () => {
          idleCallbackIdRef.current = null;
          markContentReady();
        },
        { timeout: SIDEBAR_IDLE_MOUNT_FALLBACK_MS },
      );
    } else {
      timeoutIdRef.current = window.setTimeout(() => {
        timeoutIdRef.current = null;
        markContentReady();
      }, SIDEBAR_IDLE_MOUNT_FALLBACK_MS);
    }

    return () => {
      if (idleCallbackIdRef.current !== null && typeof window.cancelIdleCallback === "function") {
        window.cancelIdleCallback(idleCallbackIdRef.current);
        idleCallbackIdRef.current = null;
      }
      if (timeoutIdRef.current !== null) {
        window.clearTimeout(timeoutIdRef.current);
        timeoutIdRef.current = null;
      }
    };
  }, [contentVisible]);

  const handlePeekLeave = () => {
    if (isPinned) return;
    if (openOverlaysRef.current.size > 0) {
      suppressedPeekLeaveRef.current = true;
      return;
    }
    onPeekOpenChange?.(false);
  };

  const handlePeekEnter = (event: ReactPointerEvent<HTMLElement>) => {
    if (!event.currentTarget.contains(event.target as Node)) return;
    suppressedPeekLeaveRef.current = false;
  };

  const handlePinToggle = () => {
    if (isPinned) onPeekOpenChange?.(true);
    onPinnedChange?.(!isPinned);
  };

  const handleCollapse = () => {
    onPeekOpenChange?.(false);
    if (isPinned) onPinnedChange?.(false);
  };

  const content = contentVisible ? (
    isContentReady ? (
      <ParametersSidebarContent
        defaultTab={defaultTab}
        tabs={tabs}
        isPinned={isPinned}
        onPinToggle={handlePinToggle}
        onCollapse={handleCollapse}
        onOverlayOpenChange={handleOverlayOpenChange}
      />
    ) : (
      <div className="flex-1 px-4 py-4">
        <div className="rounded-lg border border-dashed border-border/70 p-4 text-xs text-muted-foreground">
          {t("chat.parameters.loadingSidebar")}
        </div>
      </div>
    )
  ) : null;

  const expandedPanel = (
    <div className="bg-card border border-border rounded-lg h-full flex flex-col overflow-hidden">{content}</div>
  );

  const expandedPanelContainer = (
    <div
      className={cn("absolute inset-y-0 right-0 z-30 h-full w-80", !isPinned && !isPeekOpen && "hidden")}
      data-testid="chat-parameters-expanded"
    >
      {expandedPanel}
    </div>
  );

  return (
    <section
      aria-label={t("chat.parameters.title")}
      data-testid="chat-parameters-panel"
      data-parameters-panel-state={isPinned ? "pinned" : isPeekOpen ? "peek" : "rail"}
      onPointerEnter={handlePeekEnter}
      onPointerLeave={handlePeekLeave}
      className={cn("relative h-full transition-[width] duration-300", isPinned ? "w-80" : "w-0", className)}
    >
      {expandedPanelContainer}
    </section>
  );
};

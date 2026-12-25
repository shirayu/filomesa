import type { QueryClient } from "@tanstack/react-query";
import { useCallback, useEffect, useRef } from "react";
import type { useNavigate } from "react-router";
import { CACHE_KEYS } from "@/constants/cache";
import { ROUTES } from "@/constants/routes.gen";
import { runSerializedChatSave } from "@/features/chat/sessions/chatSaveCoordinator";
import { chatSessionService } from "@/features/chat/sessions/chatSessionService";
import { buildCreateChatSessionRequest } from "@/features/chat/sessions/savePayload";
import {
  invalidateWorkflowExecutionHistoryCache,
  syncCanonicalHistoryCache,
} from "@/features/chat/sessions/sessionCacheSync";
import type { ChatBoundaryKey } from "@/features/chat/shared/chatBoundaryKey";
import { CHAT_BOUNDARY_KEYS, createSessionChatBoundaryKey } from "@/features/chat/shared/chatBoundaryKey";
import { useLatestRef } from "@/hooks/useLatestRef";
import type { UserSettingResponse } from "@/types/api/types.gen";
import type { Message } from "@/types/chat";
import {
  type MessageId,
  parseSaveSequence,
  type SaveSequence,
  type SessionId,
  type WireModelId,
} from "@/types/semantic-types.gen";
import { type DirtySaveJob, isOfflineError } from "./chatDirtySaveJob";
import type { ChatSaveStatusController } from "./chatSaveStatus";
import { synchronizeCanonicalMessages } from "./useChatPageEffects.helpers";

interface UseAutoSaveEffectParams {
  isTempMode: boolean;
  allMessages: Message[];
  activeMessageId: MessageId | null;
  generationFinalizedVersion: number;
  currentSessionId: SessionId | undefined;
  selectedModel: WireModelId | null;
  setting: UserSettingResponse;
  preservedActiveMessageIdRef: React.RefObject<MessageId | null | undefined>;
  saveStatusController: ChatSaveStatusController;
  setCurrentSessionId: (id: SessionId | undefined) => void;
  onSessionPromoted?: (id: SessionId) => void;
  applyCanonicalMessage: (
    optimisticId: MessageId,
    message: NonNullable<SaveSessionResult>["saved_messages"][number],
  ) => void;
  navigate: ReturnType<typeof useNavigate>;
  queryClient: QueryClient;
  triggerSavedSession: (sessionId: SessionId, messages?: Message[]) => Promise<void>;
  dirtySaveBoundaryKeyRef: React.RefObject<ChatBoundaryKey | null>;
  registerDirtySaveRetry: (retry: (() => void) | null) => void;
  onAutoSaveError: (error: unknown) => void;
}

type SaveSessionResult = Awaited<ReturnType<typeof chatSessionService.saveSession>>;

export const useAutoSaveEffect = ({
  isTempMode,
  allMessages,
  activeMessageId,
  generationFinalizedVersion,
  currentSessionId,
  selectedModel,
  setting,
  preservedActiveMessageIdRef,
  saveStatusController,
  setCurrentSessionId,
  onSessionPromoted,
  applyCanonicalMessage,
  navigate,
  queryClient,
  triggerSavedSession,
  dirtySaveBoundaryKeyRef,
  registerDirtySaveRetry,
  onAutoSaveError,
}: UseAutoSaveEffectParams) => {
  const autoSaveRequestIdRef = useRef(0);
  const lastSavedGenerationVersionRef = useRef(generationFinalizedVersion);
  const dirtySaveJobRef = useRef<DirtySaveJob | null>(null);
  const retryInFlightSequenceRef = useRef<SaveSequence | null>(null);
  const { markError, markOffline, markSaved, markSaving, resetForBoundaryChange } = saveStatusController;

  const boundaryKey = currentSessionId
    ? createSessionChatBoundaryKey(currentSessionId)
    : isTempMode
      ? CHAT_BOUNDARY_KEYS.temp
      : CHAT_BOUNDARY_KEYS.new;
  const latestBoundaryKeyRef = useLatestRef<ChatBoundaryKey>(boundaryKey);

  useEffect(() => {
    const dirtyJob = dirtySaveJobRef.current;
    if (!dirtyJob || dirtyJob.boundaryKey === boundaryKey) {
      return;
    }
    dirtySaveJobRef.current = null;
    dirtySaveBoundaryKeyRef.current = null;
    retryInFlightSequenceRef.current = null;
    resetForBoundaryChange();
  }, [boundaryKey, dirtySaveBoundaryKeyRef, resetForBoundaryChange]);

  const clearDirtySaveJob = useCallback(
    (job: DirtySaveJob) => {
      if (dirtySaveJobRef.current?.saveSequence !== job.saveSequence) {
        return;
      }
      dirtySaveJobRef.current = null;
      dirtySaveBoundaryKeyRef.current = null;
      retryInFlightSequenceRef.current = null;
    },
    [dirtySaveBoundaryKeyRef],
  );

  const isCurrentJob = useCallback((job: DirtySaveJob) => {
    const dirtyJob = dirtySaveJobRef.current;
    return dirtyJob?.saveSequence === job.saveSequence && dirtyJob.boundaryKey === job.boundaryKey;
  }, []);

  const isRouteStillEligibleForJob = useCallback(
    (job: DirtySaveJob) => latestBoundaryKeyRef.current === job.boundaryKey,
    [latestBoundaryKeyRef],
  );

  const applySaveSuccess = useCallback(
    (job: DirtySaveJob, result: SaveSessionResult) => {
      if (!isRouteStillEligibleForJob(job)) {
        return;
      }
      if (result?.session?.id && !job.sessionId) {
        if (!isTempMode) onSessionPromoted?.(result.session.id);
        setCurrentSessionId(result.session.id);
        void navigate(`${ROUTES.CHAT}/${result.session.id}`, { replace: false });
      }
      void queryClient.invalidateQueries({ queryKey: CACHE_KEYS.CHAT_SESSIONS });
      synchronizeCanonicalMessages(result?.saved_messages, job.messages, applyCanonicalMessage);
      syncCanonicalHistoryCache(queryClient, result, job.sessionId);
      invalidateWorkflowExecutionHistoryCache(queryClient, result, job.sessionId);
      markSaved();
      lastSavedGenerationVersionRef.current = Math.max(lastSavedGenerationVersionRef.current, job.generationVersion);
      clearDirtySaveJob(job);
      const autoTitleGenerationEnabled = setting.settings?.chat?.title_generation?.auto_title_generation_enabled;
      if (autoTitleGenerationEnabled && result?.session?.id && !result?.session?.title) {
        void triggerSavedSession(result.session.id, job.messages);
      }
    },
    [
      applyCanonicalMessage,
      clearDirtySaveJob,
      isRouteStillEligibleForJob,
      navigate,
      markSaved,
      isTempMode,
      onSessionPromoted,
      setting.settings?.chat?.title_generation?.auto_title_generation_enabled,
      queryClient,
      setCurrentSessionId,
      triggerSavedSession,
    ],
  );

  const recordDirtySaveFailure = useCallback(
    (job: DirtySaveJob, error: unknown, isOffline: boolean) => {
      dirtySaveJobRef.current = { ...job, lastError: error, isOffline };
      dirtySaveBoundaryKeyRef.current = job.boundaryKey;
      onAutoSaveError(error);
      if (isOffline) {
        markOffline();
      } else {
        markError();
      }
    },
    [dirtySaveBoundaryKeyRef, markError, markOffline, onAutoSaveError],
  );

  const updateDirtySaveFailure = useCallback(
    (job: DirtySaveJob, error: unknown) => {
      if (!isCurrentJob(job)) {
        return;
      }
      retryInFlightSequenceRef.current = null;
      recordDirtySaveFailure({ ...job, attemptCount: job.attemptCount + 1 }, error, isOfflineError());
    },
    [isCurrentJob, recordDirtySaveFailure],
  );

  const executeDirtySaveRetry = useCallback(
    (source: "manual" | "online") => {
      const job = dirtySaveJobRef.current;
      if (!job || retryInFlightSequenceRef.current === job.saveSequence) {
        return;
      }
      if (source === "online" && job.onlineAutoRetryAttempted) {
        return;
      }

      const retryJob = source === "online" ? { ...job, onlineAutoRetryAttempted: true } : job;
      dirtySaveJobRef.current = retryJob;
      retryInFlightSequenceRef.current = retryJob.saveSequence;
      markSaving();

      runSerializedChatSave(retryJob.boundaryKey, () => chatSessionService.saveSessionRequest(retryJob.request))
        .then((result) => {
          retryInFlightSequenceRef.current = null;
          if (!isCurrentJob(retryJob)) {
            return;
          }
          applySaveSuccess(retryJob, result);
        })
        .catch((error: unknown) => {
          console.error("Failed to retry chat save:", error);
          updateDirtySaveFailure(retryJob, error);
        });
    },
    [applySaveSuccess, isCurrentJob, markSaving, updateDirtySaveFailure],
  );

  useEffect(() => {
    registerDirtySaveRetry(() => executeDirtySaveRetry("manual"));
    return () => registerDirtySaveRetry(null);
  }, [executeDirtySaveRetry, registerDirtySaveRetry]);

  useEffect(() => {
    const handleOnline = () => executeDirtySaveRetry("online");
    // lint: singleton-effect-owner - page facade owns dirty-save online retry for the active ChatBoundaryKey
    window.addEventListener("online", handleOnline);
    return () => window.removeEventListener("online", handleOnline);
  }, [executeDirtySaveRetry]);

  // biome-ignore lint/correctness/useExhaustiveDependencies: Intentionally omitting some deps to prevent infinite loop
  useEffect(() => {
    if (isTempMode) {
      lastSavedGenerationVersionRef.current = generationFinalizedVersion;
      return;
    }

    if (currentSessionId) {
      lastSavedGenerationVersionRef.current = generationFinalizedVersion;
      return;
    }

    const shouldAutoSave = generationFinalizedVersion > lastSavedGenerationVersionRef.current && allMessages.length > 0;
    if (!shouldAutoSave) {
      return;
    }

    const saveTargetMessages = allMessages;
    const saveTargetActiveId = activeMessageId;
    const saveTargetGenerationVersion = generationFinalizedVersion;
    const saveTargetBoundaryKey = boundaryKey;
    const saveTargetRequest = buildCreateChatSessionRequest(saveTargetMessages);
    lastSavedGenerationVersionRef.current = saveTargetGenerationVersion;
    const saveRequestId = parseSaveSequence(autoSaveRequestIdRef.current + 1);
    autoSaveRequestIdRef.current = saveRequestId;
    const saveJob: DirtySaveJob = {
      saveSequence: saveRequestId,
      boundaryKey: saveTargetBoundaryKey,
      request: saveTargetRequest,
      messages: saveTargetMessages,
      activeMessageId: saveTargetActiveId,
      sessionId: currentSessionId,
      generationVersion: saveTargetGenerationVersion,
      attemptCount: 0,
      lastError: null,
      isOffline: false,
      onlineAutoRetryAttempted: false,
    };

    preservedActiveMessageIdRef.current = saveTargetActiveId;
    markSaving();

    const handleSaveSuccess = (result: SaveSessionResult) => {
      if (saveRequestId !== autoSaveRequestIdRef.current) {
        return;
      }
      applySaveSuccess(saveJob, result);
    };

    const handleSaveError = (error: unknown) => {
      if (saveRequestId !== autoSaveRequestIdRef.current) {
        return;
      }
      console.error("Failed to auto-save session:", error);
      recordDirtySaveFailure({ ...saveJob, attemptCount: 1 }, error, isOfflineError());
    };
    runSerializedChatSave(saveTargetBoundaryKey, () => chatSessionService.saveSessionRequest(saveTargetRequest))
      .then(handleSaveSuccess)
      .catch(handleSaveError);
  }, [
    generationFinalizedVersion,
    isTempMode,
    currentSessionId,
    allMessages,
    allMessages.length,
    setting.settings?.chat?.title_generation?.auto_title_generation_enabled,
    selectedModel,
    triggerSavedSession,
    boundaryKey,
    applySaveSuccess,
    recordDirtySaveFailure,
    markSaving,
  ]);
};

import { useCallback, useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { buildWorkflowUiActionEvent, type WorkflowUiActionEventInput } from "@/features/chat/automation/events";
import { applyWorkflowUiActionAutomation } from "@/features/chat/automation/runtime";
import { usePendingMediaCleanup } from "@/features/chat/hooks/usePendingMediaCleanup";
import { useTempChatReset } from "@/hooks/useTempChatReset";
import { useTempChatSaveAction } from "@/hooks/useTempChatSaveAction";
import { NOTIFICATION_LEVEL } from "@/types/notifications";
import type { MediaAssetId } from "@/types/semantic-types.gen";
import { clearReactPerformanceMeasures } from "./clearReactPerformanceMeasures";
import { buildWorkflowInteractionActivityLogEntry } from "./useChatPageEffects.helpers";
import { useChatPageHandlers } from "./useChatPageHandlers";
import { useChatPageModelChoice } from "./useChatPageModelChoice";
import { useChatPageProps } from "./useChatPageProps";
import { useChatPageState } from "./useChatPageState";
import { useSwitchIndicatorVisible } from "./useChatSessionLifecycle.presentationStatus";

export const useChatPageFacade = () => {
  useEffect(() => {
    clearReactPerformanceMeasures();
    return clearReactPerformanceMeasures;
  });

  const { t } = useTranslation();
  const state = useChatPageState();
  const handlers = useChatPageHandlers(state);
  const modelChoice = useChatPageModelChoice(state, handlers);
  const { registerResetHandler } = useTempChatReset();
  const props = useChatPageProps(state, handlers, modelChoice);
  const { setSaveAction, resetSaveAction } = useTempChatSaveAction();
  const { deletePendingKeys } = usePendingMediaCleanup();

  const {
    meta: { isLoadingHistory, presentationStatus, historyIsFetching, sessionMeta },
    chat: {
      actions: { clearChat },
      data: { allMessages, isLoading },
    },
    models: { selectedModel },
    session: { isSavingTempChat, isTempMode, saveTempChat, setTempChatTitle, sessionId },
    params: {
      chatParams,
      workingPromptConfig,
      runtimeWorkflows,
      workflowInteractions,
      applyUiActionInteractions,
      appendActivityLog,
      onNotification,
      fillComposerTextRef,
    },
  } = state;

  const { messages } = state.chat.data;

  // Resolved title for the session currently identified by sessionId, or undefined while its
  // metadata has not arrived yet (e.g. right after switching sessions, before the new session's
  // query settles). Never mixes in another session's title.
  const resolvedSessionTitle = sessionId && sessionMeta?.title ? sessionMeta.title : undefined;

  const [pageTitle, setPageTitle] = useState<string>(() => t("chat.actions.newChat"));

  useEffect(() => {
    if (isTempMode) {
      // Temp chats must never leak content into document.title, since browser
      // history records the title at each change and temp chats are not persisted.
      setPageTitle(allMessages.length > 0 ? t("chat.actions.tempChatInProgress") : t("chat.actions.newTempChat"));
      return;
    }
    if (!sessionId) {
      setPageTitle(t("chat.actions.newChat"));
      return;
    }
    if (resolvedSessionTitle === undefined) {
      // The session just switched (or is loading for the first time) and its title has not
      // resolved yet. Keep showing whatever title was on screen instead of falling back to a
      // generic label, so document.title never flashes through an intermediate value.
      return;
    }
    setPageTitle(resolvedSessionTitle);
  }, [allMessages.length, isTempMode, resolvedSessionTitle, sessionId, t]);

  useEffect(() => {
    return registerResetHandler(() => {
      const pendingKeys = allMessages.flatMap((msg) =>
        (msg.parts ?? [])
          .filter(
            (p): p is { type: "image"; media_asset_id: MediaAssetId } => p.type === "image" && "media_asset_id" in p,
          )
          .map((p) => p.media_asset_id),
      );
      if (pendingKeys.length > 0) {
        void deletePendingKeys(pendingKeys);
      }
      clearChat();
      setTempChatTitle(null);
    });
  }, [registerResetHandler, allMessages, deletePendingKeys, clearChat, setTempChatTitle]);

  useEffect(() => {
    if (!isTempMode) {
      resetSaveAction();
      return;
    }

    setSaveAction({
      isVisible: allMessages.length > 0,
      isDisabled: isLoading || allMessages.length === 0 || isSavingTempChat,
      isSaving: isSavingTempChat,
      onSave: saveTempChat,
    });
  }, [allMessages.length, isLoading, isSavingTempChat, isTempMode, resetSaveAction, saveTempChat, setSaveAction]);

  // biome-ignore lint/correctness/useExhaustiveDependencies: Reset only when page unmounts
  useEffect(() => {
    return () => {
      resetSaveAction();
    };
  }, []);

  const handleWorkflowUiAction = useCallback(
    async (
      actionPayload: Omit<
        WorkflowUiActionEventInput,
        "session_id" | "selectedModel" | "chatParams" | "chatPromptConfig"
      >,
    ) => {
      if (!selectedModel) {
        onNotification({ level: NOTIFICATION_LEVEL.WARNING, messageKey: "chat.workflow.actionRequiresModel" });
        return;
      }
      const event = buildWorkflowUiActionEvent({
        ...actionPayload,
        session_id: sessionId ?? null,
        selectedModel,
        chatParams,
        chatPromptConfig: workingPromptConfig,
        requestMessages: messages,
      });
      const result = await applyWorkflowUiActionAutomation({
        event,
        workflows: runtimeWorkflows,
      });
      applyUiActionInteractions(result.targetWorkflowId, result.interactions, actionPayload.clear_on_action ?? true);
      const lastComposerAction = result.composerActions.at(-1);
      if (lastComposerAction) fillComposerTextRef.current?.(lastComposerAction.text);
      appendActivityLog(
        buildWorkflowInteractionActivityLogEntry({
          trigger: event.trigger,
          event: event.event,
          selectedWorkflowIds: result.selectedWorkflowIds,
          trace: result.debugTrace,
          interactionStates: [
            {
              workflow_id: result.targetWorkflowId,
              interactions: result.interactions,
            },
          ],
        }),
      );
      for (const notification of result.notifications) {
        onNotification(notification);
      }
    },
    [
      messages,
      selectedModel,
      chatParams,
      workingPromptConfig,
      appendActivityLog,
      applyUiActionInteractions,
      fillComposerTextRef,
      onNotification,
      sessionId,
      runtimeWorkflows,
    ],
  );

  const isSwitchIndicatorTextVisible = useSwitchIndicatorVisible(historyIsFetching);

  return {
    isLoadingHistory,
    presentationStatus,
    isSwitchIndicatorTextVisible,
    loadingLabel: t("common.states.loading"),
    pageTitle,
    layoutProps: props,
    workflowInteractions,
    handleWorkflowUiAction,
  };
};

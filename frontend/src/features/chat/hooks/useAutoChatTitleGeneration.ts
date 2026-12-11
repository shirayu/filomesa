import { useCallback, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { useApiErrorHandler } from "@/hooks/api/useApiErrorHandler";
import type { Message } from "@/types/chat";
import type { SessionId } from "@/types/semantic-types.gen";
import { BEFORE_STREAM_START_REQUEST_SOURCE_MODE } from "@/types/workflow/contracts.gen";
import { deriveDecisionTitle } from "../services/decisionTitle";
import { buildTitleGenerationOptions } from "../services/titleGenerationOptions";
import { titleGenerationService } from "../services/titleGenerationService";
import { useGenerateChatSessionTitle } from "../sessions/useChatSessionTitleQueries";
import { useDecisionTitleTriggers } from "./useAutoChatTitleGeneration.decision";
import {
  canTriggerTempSession,
  hasSufficientMessages,
  rememberPendingSavedTitleIntent,
} from "./useAutoChatTitleGeneration.guards";
import { useAutoChatTitleGenerationLifecycle, usePendingSavedTitleRetry } from "./useAutoChatTitleGeneration.lifecycle";
import {
  runAutoTitle,
  useAutoTitleRunControl,
  useStableTitleErrorReporter,
} from "./useAutoChatTitleGeneration.runControl";
import { canTriggerSavedSession, type PendingSavedTitleIntent } from "./useAutoChatTitleGeneration.saved";
import { resolveAutoTitleSettings, useAutoTitleModel } from "./useAutoChatTitleGeneration.settings";
import type { AutoTitleGenerationArgs, AutoTitleGenerationResult } from "./useAutoChatTitleGeneration.types";
import {
  handleSavedTitleWithoutModelResult,
  reportMissingDedicatedTitleModel,
  reportMissingTitleModelAfterConversationSelection,
  resolveSavedTitleOverrideEligibility,
  resolveTempTitleOverrideEligibility,
} from "./useAutoChatTitleGeneration.workflow";

export const useAutoChatTitleGeneration = ({
  messages,
  isLoading,
  setting,
  selectedModel,
  modelCapabilities,
  automationWorkflows,
  isTempMode,
  tempTitle,
  setTempTitle,
  sessionId,
  sessionTitle,
}: AutoTitleGenerationArgs): AutoTitleGenerationResult => {
  const {
    autoTitleGenerationEnabled,
    titlePrompt,
    titleGenerationMediaEnabled,
    titleGenerationContextMaxChars,
    titleGenerationModelEnabled,
    titleGenerationModelId,
  } = resolveAutoTitleSettings(setting);
  const { t } = useTranslation();
  const { handleError } = useApiErrorHandler("chat");
  const reportTempTitleError = useStableTitleErrorReporter();
  const { mutateAsync: generateTitle } = useGenerateChatSessionTitle();
  const { titleModel, titleModelCapabilities, titleModelLeaseRunner } = useAutoTitleModel({
    enabled: titleGenerationModelEnabled,
    modelId: titleGenerationModelId,
    selectedModel,
    modelCapabilities,
  });
  const [isGeneratingTempTitle, setIsGeneratingTempTitle] = useState(false);
  const isGeneratingTempTitleRef = useRef(false);
  const hasGeneratedSavedRef = useRef(false);
  const hasGeneratedTempRef = useRef(false);
  const savedSessionRef = useRef<SessionId | undefined>(sessionId);
  const pendingSavedTitleIntentRef = useRef<PendingSavedTitleIntent | null>(null);
  const { isGeneratingSavedTitle, beginSaved, beginTemp, stop } = useAutoTitleRunControl({
    hasGeneratedTempRef,
    isGeneratingTempTitleRef,
    pendingSavedTitleIntentRef,
    setIsGeneratingTempTitle,
  });
  useAutoChatTitleGenerationLifecycle({
    sessionId,
    sessionTitle,
    isTempMode,
    tempTitle,
    hasGeneratedSavedRef,
    pendingSavedTitleIntentRef,
    savedSessionRef,
    hasGeneratedTempRef,
    setIsGeneratingTempTitle,
  });
  const { triggerSavedDecisionTitle, applyTempDecisionTitle } = useDecisionTitleTriggers({
    messages,
    isLoading,
    isTempMode,
    sessionId,
    sessionTitle,
    tempTitle,
    setTempTitle,
    hasGeneratedSavedRef,
    hasGeneratedTempRef,
  });
  const triggerSavedSession = useCallback(
    async (targetSessionId?: SessionId | null, generationMessages?: Message[]) => {
      const requestMessages = generationMessages ?? messages;
      const decisionTitle = deriveDecisionTitle(requestMessages);
      if (decisionTitle !== null) {
        await triggerSavedDecisionTitle(targetSessionId, requestMessages, decisionTitle);
        return;
      }
      const { candidate: hasTitleOverrideCandidate, guards } = resolveSavedTitleOverrideEligibility({
        conversationModel: selectedModel,
        messages: requestMessages,
        prompt: titlePrompt,
        automationWorkflows,
        titleGenerationMediaEnabled,
        modelCapabilities: titleModelCapabilities,
        contextMaxChars: titleGenerationContextMaxChars,
        targetSessionId,
        isEnabled: autoTitleGenerationEnabled,
        hasModel: !!titleModel && !!selectedModel,
        isLoading,
        hasSufficientMessages: hasSufficientMessages(requestMessages),
        hasGenerated: hasGeneratedSavedRef.current,
        hasExistingTitle: Boolean(sessionTitle),
      });
      if (
        reportMissingTitleModelAfterConversationSelection(
          selectedModel,
          titleGenerationModelEnabled,
          titleGenerationModelId,
          hasTitleOverrideCandidate,
          (error) => handleError(error, t("chat.sessions.titleGenerateError")),
        )
      )
        return;
      if (!canTriggerSavedSession(guards)) {
        rememberPendingSavedTitleIntent(
          pendingSavedTitleIntentRef,
          targetSessionId,
          isTempMode,
          guards,
          requestMessages,
        );
        return;
      }
      if (!targetSessionId) return;
      hasGeneratedSavedRef.current = true;
      const reportSavedError = (error: unknown) =>
        handleError(error, t("chat.sessions.titleGenerateError"), undefined, "client-coded");
      await runAutoTitle(
        beginSaved(),
        (signal) =>
          generateTitle({
            sessionId: targetSessionId,
            conversationModel: selectedModel!,
            model: titleModel,
            messages: requestMessages,
            automationWorkflows,
            sourceMode: BEFORE_STREAM_START_REQUEST_SOURCE_MODE.AUTO,
            signal,
            ...buildTitleGenerationOptions(titleGenerationMediaEnabled, titleModelCapabilities),
          }),
        {
          onResult: (result) => {
            if (titleModel || result) return;
            handleSavedTitleWithoutModelResult({
              enabled: titleGenerationModelEnabled,
              modelId: titleGenerationModelId,
              generatedRef: hasGeneratedSavedRef,
              pendingIntentRef: pendingSavedTitleIntentRef,
              targetSessionId,
              isTempMode,
              guards,
              messages: requestMessages,
              reportError: (error) => handleError(error, t("chat.sessions.titleGenerateError")),
            });
          },
          onError: reportSavedError,
        },
      );
    },
    [
      automationWorkflows,
      generateTitle,
      beginSaved,
      handleError,
      isLoading,
      messages,
      autoTitleGenerationEnabled,
      titleGenerationMediaEnabled,
      titleGenerationContextMaxChars,
      titlePrompt,
      titleGenerationModelEnabled,
      titleGenerationModelId,
      titleModelCapabilities,
      titleModel,
      selectedModel,
      sessionTitle,
      isTempMode,
      triggerSavedDecisionTitle,
      t,
    ],
  );
  usePendingSavedTitleRetry({
    pendingSavedTitleIntentRef,
    isTempMode,
    sessionId,
    sessionTitle,
    isLoading,
    hasTitleModel: !!titleModel,
    isEnabled: autoTitleGenerationEnabled,
    triggerSavedSession,
  });
  const triggerTempSession = useCallback(async () => {
    const decisionTitle = deriveDecisionTitle(messages);
    if (decisionTitle !== null) {
      applyTempDecisionTitle(decisionTitle);
      return;
    }
    const { candidate: hasTitleOverrideCandidate, guards } = resolveTempTitleOverrideEligibility({
      conversationModel: selectedModel,
      messages,
      prompt: titlePrompt,
      automationWorkflows,
      titleGenerationMediaEnabled,
      modelCapabilities: titleModelCapabilities,
      contextMaxChars: titleGenerationContextMaxChars,
      isTempMode,
      isEnabled: autoTitleGenerationEnabled,
      hasModel: !!titleModel && !!selectedModel,
      hasTempTitle: !!tempTitle,
      isProcessing: isLoading || isGeneratingTempTitleRef.current,
      hasSufficientMessages: hasSufficientMessages(messages),
      hasGenerated: hasGeneratedTempRef.current,
    });
    if (
      reportMissingTitleModelAfterConversationSelection(
        selectedModel,
        titleGenerationModelEnabled,
        titleGenerationModelId,
        hasTitleOverrideCandidate,
        reportTempTitleError,
      )
    )
      return;
    if (!canTriggerTempSession(guards) || !selectedModel) return;
    await runAutoTitle(
      beginTemp(),
      (signal) =>
        titleGenerationService.generateTitle(messages, titlePrompt, titleModel, {
          conversationModel: selectedModel,
          automationWorkflows,
          sourceMode: BEFORE_STREAM_START_REQUEST_SOURCE_MODE.AUTO,
          contextMaxChars: titleGenerationContextMaxChars,
          runWithModelLease: titleModelLeaseRunner,
          signal,
          ...buildTitleGenerationOptions(titleGenerationMediaEnabled, titleModelCapabilities),
        }),
      {
        onResult: (generatedTitle) => {
          if (generatedTitle !== null) {
            setTempTitle(generatedTitle);
            hasGeneratedTempRef.current = true;
          } else {
            reportMissingDedicatedTitleModel(titleGenerationModelEnabled, titleGenerationModelId, reportTempTitleError);
          }
        },
        onError: (error) => {
          reportTempTitleError(error);
          hasGeneratedTempRef.current = true;
        },
      },
    );
  }, [
    isLoading,
    isTempMode,
    messages,
    automationWorkflows,
    autoTitleGenerationEnabled,
    titlePrompt,
    titleGenerationModelEnabled,
    titleGenerationModelId,
    titleModel,
    titleModelCapabilities,
    titleModelLeaseRunner,
    titleGenerationMediaEnabled,
    titleGenerationContextMaxChars,
    selectedModel,
    setTempTitle,
    tempTitle,
    applyTempDecisionTitle,
    beginTemp,
    reportTempTitleError,
  ]);

  return {
    triggerSavedSession,
    triggerTempSession,
    isGenerating: isGeneratingSavedTitle || isGeneratingTempTitle,
    stop,
  };
};

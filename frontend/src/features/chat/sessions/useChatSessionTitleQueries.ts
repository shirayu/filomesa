import { useQueryClient } from "@tanstack/react-query";
import { CACHE_KEYS } from "@/constants/cache";
import type { WorkflowDefinition } from "@/features/chat/automation/types";
import { messageFromResponse } from "@/features/chat/messages/tree";
import { useApiMutation } from "@/hooks/api/useApiMutation";
import { useModelControl } from "@/hooks/resources/useModelControl";
import { useModels } from "@/hooks/resources/useModels";
import { useUserSetting } from "@/hooks/useUserSetting";
import { USER_SETTING_DEFAULTS } from "@/types/api/contracts.gen";
import type { ModelCapabilities, UpdateChatSessionTitleResponse } from "@/types/api/types.gen";
import type { Message } from "@/types/chat";
import { CLIENT_ERROR_CODE, ClientCodedError } from "@/types/errors";
import type { SessionId, WireModelId } from "@/types/semantic-types.gen";
import type { BeforeStreamStartRequestSourceMode } from "@/types/workflow/contracts.gen";
import {
  requireTitleGenerationModel,
  resolveTitleGenerationModel,
  resolveTitleModelLeaseRunner,
} from "../services/titleGenerationModel";
import { buildTitleGenerationOptions } from "../services/titleGenerationOptions";
import { titleGenerationService } from "../services/titleGenerationService";
import { triggerChatHistoryReconciliation } from "./chatHistoryReconciliationTrigger";
import {
  restoreSessionQueries,
  type SessionQuerySnapshot,
  snapshotSessionQueries,
  syncSessionMetaCache,
} from "./chatSessionQueryCache";
import { chatSessionService } from "./chatSessionService";

const needsTitleWorkflowPreflight = (
  automationWorkflows: readonly WorkflowDefinition[] | undefined,
  sourceMode: BeforeStreamStartRequestSourceMode | null | undefined,
): boolean => automationWorkflows !== undefined || sourceMode != null;

interface TitleUpdateContext {
  previousData?: SessionQuerySnapshot[];
}

interface GenerateTitleVariables {
  sessionId: SessionId;
  conversationModel: WireModelId;
  model: WireModelId | null;
  messages?: Message[];
  automationWorkflows?: readonly WorkflowDefinition[];
  sourceMode?: BeforeStreamStartRequestSourceMode | null;
  modelCapabilities?: ModelCapabilities;
  signal?: AbortSignal;
}

export const useGenerateChatSessionTitle = () => {
  const queryClient = useQueryClient();
  const { setting } = useUserSetting();
  const { runWithModelLease } = useModelControl();
  const { availableModels } = useModels();

  return useApiMutation<
    UpdateChatSessionTitleResponse | undefined,
    unknown,
    GenerateTitleVariables,
    TitleUpdateContext
  >({
    failurePolicy: { kind: "handled" },
    authRecoveryPolicy: { mode: "authenticated-only" },
    mutationFn: async ({
      sessionId,
      conversationModel,
      model,
      messages,
      automationWorkflows,
      sourceMode,
      modelCapabilities,
      signal,
    }) => {
      signal?.throwIfAborted();
      let messagesToUse = messages ?? [];
      if (messagesToUse.length === 0) {
        const historyData = await chatSessionService.getChatHistory(sessionId);
        const historyMessages = historyData?.runtime_history.messages ?? [];
        if (historyMessages.length === 0) {
          throw new ClientCodedError(CLIENT_ERROR_CODE.TITLE_GENERATION_MESSAGES_REQUIRED, undefined, {
            historyMessageCount: 0,
          });
        }
        messagesToUse = historyMessages.map((msg) => ({
          ...messageFromResponse(msg),
          isStreaming: false,
        }));
      }

      const titleOptions = buildTitleGenerationOptions(
        setting.settings.chat.title_generation.title_generation_media_enabled,
        modelCapabilities,
      );
      const contextMaxChars =
        setting.settings.chat.title_generation.title_generation_context_max_chars ??
        USER_SETTING_DEFAULTS.settings.chat.title_generation.title_generation_context_max_chars;
      const titleModel = resolveTitleGenerationModel(setting.settings.chat.title_generation, model);
      const titleModelLeaseRunner = resolveTitleModelLeaseRunner(titleModel, availableModels, runWithModelLease);
      const usesWorkflowPreflight = needsTitleWorkflowPreflight(automationWorkflows, sourceMode);
      const generate = () =>
        automationWorkflows || sourceMode
          ? titleGenerationService.generateTitle(
              messagesToUse,
              setting.settings.chat.title_generation.auto_title_generation_prompt ??
                USER_SETTING_DEFAULTS.settings.chat.title_generation.auto_title_generation_prompt,
              titleModel,
              {
                conversationModel,
                automationWorkflows,
                sourceMode,
                contextMaxChars,
                signal,
                ...(usesWorkflowPreflight && titleModelLeaseRunner ? { runWithModelLease: titleModelLeaseRunner } : {}),
                ...titleOptions,
              },
            )
          : titleGenerationService.generateTitle(
              messagesToUse,
              setting.settings.chat.title_generation.auto_title_generation_prompt ??
                USER_SETTING_DEFAULTS.settings.chat.title_generation.auto_title_generation_prompt,
              titleModel,
              { conversationModel, contextMaxChars, signal, ...titleOptions },
            );
      const generatedTitle =
        usesWorkflowPreflight || !titleModel || !titleModelLeaseRunner
          ? await generate()
          : await titleModelLeaseRunner(titleModel, generate);
      if (generatedTitle === null) return undefined;
      signal?.throwIfAborted();

      return chatSessionService.updateTitle(sessionId, generatedTitle);
    },
    onMutate: async () => {
      await queryClient.cancelQueries({ queryKey: CACHE_KEYS.CHAT_SESSIONS });

      const previousData = snapshotSessionQueries(queryClient);

      return { previousData };
    },
    onError: (_err, _variables, context) => {
      restoreSessionQueries(queryClient, context?.previousData);
    },
    onSettled: (data, _error, { sessionId }) => {
      void queryClient.invalidateQueries({ queryKey: CACHE_KEYS.CHAT_SESSIONS });
      void triggerChatHistoryReconciliation(queryClient, sessionId, "mutation-completion");
      syncSessionMetaCache(queryClient, sessionId, data);
    },
  });
};

export interface GenerateMultipleTitlesVariables {
  conversationModel: WireModelId;
  model: WireModelId;
  messages?: Message[];
  sessionId?: SessionId;
  automationWorkflows?: readonly WorkflowDefinition[];
  sourceMode?: BeforeStreamStartRequestSourceMode | null;
  modelCapabilities?: ModelCapabilities;
  signal?: AbortSignal;
}

export const useGenerateMultipleTitles = () => {
  const { setting } = useUserSetting();
  const { runWithModelLease } = useModelControl();
  const { availableModels } = useModels();

  return useApiMutation<string[], unknown, GenerateMultipleTitlesVariables>({
    failurePolicy: { kind: "handled" },
    authRecoveryPolicy: { mode: "authenticated-only" },
    mutationFn: async ({
      conversationModel,
      model,
      messages,
      sessionId,
      automationWorkflows,
      sourceMode,
      modelCapabilities,
      signal,
    }) => {
      signal?.throwIfAborted();
      let messagesToUse = messages ?? [];
      if (messagesToUse.length === 0 && sessionId) {
        const historyData = await chatSessionService.getChatHistory(sessionId);
        const historyMessages = historyData?.runtime_history.messages ?? [];
        if (historyMessages.length === 0) {
          throw new ClientCodedError(CLIENT_ERROR_CODE.TITLE_GENERATION_MESSAGES_REQUIRED, undefined, {
            historyMessageCount: 0,
          });
        }
        messagesToUse = historyMessages.map((msg) => ({
          ...messageFromResponse(msg),
          isStreaming: false,
        }));
      }

      if (messagesToUse.length === 0) {
        throw new ClientCodedError(CLIENT_ERROR_CODE.TITLE_GENERATION_MESSAGES_REQUIRED, undefined, {
          messageCount: 0,
        });
      }

      const titleOptions = buildTitleGenerationOptions(
        setting.settings.chat.title_generation.title_generation_media_enabled,
        modelCapabilities,
      );
      const contextMaxChars =
        setting.settings.chat.title_generation.title_generation_context_max_chars ??
        USER_SETTING_DEFAULTS.settings.chat.title_generation.title_generation_context_max_chars;
      const titleModel = requireTitleGenerationModel(setting.settings.chat.title_generation, model);
      const titleModelLeaseRunner = resolveTitleModelLeaseRunner(titleModel, availableModels, runWithModelLease);
      const generate = () =>
        titleGenerationService.generateMultipleTitles(
          messagesToUse,
          setting.settings.chat.title_generation.auto_multiple_title_generation_prompt ??
            USER_SETTING_DEFAULTS.settings.chat.title_generation.auto_multiple_title_generation_prompt,
          titleModel,
          setting.settings.chat.title_generation.auto_multiple_title_generation_max_tokens ??
            USER_SETTING_DEFAULTS.settings.chat.title_generation.auto_multiple_title_generation_max_tokens,
          { conversationModel, automationWorkflows, sourceMode, contextMaxChars, signal, ...titleOptions },
        );
      return titleModelLeaseRunner ? titleModelLeaseRunner(titleModel, generate) : generate();
    },
  });
};

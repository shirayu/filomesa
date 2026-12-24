import { useCallback, useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { useParams } from "react-router";
import type { WorkflowDefinition } from "@/features/chat/automation/types";
import { useChatUrlParams } from "@/features/chat/sessions/useChatUrlParams";
import { useApiErrorHandler } from "@/hooks/api/useApiErrorHandler";
import type { ModelResponse } from "@/types/api/types.gen";
import { parseWorkflowId, trustedWireModelId, type WireModelId, type WorkflowId } from "@/types/semantic-types.gen";

interface UseChatUrlSyncOptions {
  availableModels: ModelResponse[];
  isLoadingModels: boolean;
  selectedModel: WireModelId | null;
  selectModel: (modelId: WireModelId, options?: { persist?: boolean }) => void;
  defaultModel: string | null | undefined;
  workflows: readonly WorkflowDefinition[];
  isLoadingWorkflows: boolean;
  setWorkflowEnabled: (workflowId: WorkflowId, enabled: boolean) => Promise<WorkflowDefinition>;
}

interface UseChatUrlSyncResult {
  isWorkflowSyncPending: boolean;
}

const parseWorkflowParam = (workflowParam: string | undefined): WorkflowId[] => {
  if (!workflowParam) return [];
  return Array.from(
    new Set(
      workflowParam
        .split(",")
        .map((value) => value.trim())
        .filter((value) => value.length > 0),
    ),
  )
    .flatMap((value) => {
      try {
        return [parseWorkflowId(value)];
      } catch {
        return [];
      }
    })
    .sort((a, b) => a.localeCompare(b));
};

const serializeWorkflowParam = (workflowIds: readonly WorkflowId[]): string | undefined => {
  if (workflowIds.length === 0) return undefined;

  return Array.from(new Set(workflowIds))
    .sort((a, b) => a.localeCompare(b))
    .join(",");
};

const clearWorkflowSyncState = ({
  pendingWorkflowUrlToStateRef,
  lastUrlWorkflowRef,
  setIsWorkflowSyncPending,
}: {
  pendingWorkflowUrlToStateRef: React.RefObject<string | undefined>;
  lastUrlWorkflowRef: React.RefObject<string | undefined>;
  setIsWorkflowSyncPending: React.Dispatch<React.SetStateAction<boolean>>;
}) => {
  pendingWorkflowUrlToStateRef.current = undefined;
  lastUrlWorkflowRef.current = undefined;
  setIsWorkflowSyncPending(false);
};

const syncPendingWorkflowState = ({
  enabledWorkflowParam,
  normalizedCurrentWorkflowParam,
  pendingWorkflowUrlToStateRef,
  lastUrlWorkflowRef,
}: {
  enabledWorkflowParam: string | undefined;
  normalizedCurrentWorkflowParam: string | undefined;
  pendingWorkflowUrlToStateRef: React.RefObject<string | undefined>;
  lastUrlWorkflowRef: React.RefObject<string | undefined>;
}) => {
  const pendingWorkflowParam = pendingWorkflowUrlToStateRef.current;
  if (!pendingWorkflowParam || normalizedCurrentWorkflowParam !== pendingWorkflowParam) {
    return false;
  }

  if (enabledWorkflowParam === pendingWorkflowParam) {
    pendingWorkflowUrlToStateRef.current = undefined;
    lastUrlWorkflowRef.current = enabledWorkflowParam;
  }

  return true;
};

export const useChatUrlSync = ({
  availableModels,
  isLoadingModels,
  selectedModel,
  selectModel,
  defaultModel,
  workflows,
  isLoadingWorkflows,
  setWorkflowEnabled,
}: UseChatUrlSyncOptions): UseChatUrlSyncResult => {
  const { id: sessionId } = useParams<{ id: string }>();
  const { params: chatUrlParams, mergeChatParams, clearChatParams } = useChatUrlParams();
  const { t } = useTranslation();
  const { handleError } = useApiErrorHandler("chat");

  const lastUrlModelRef = useRef<string | undefined>(undefined);
  const lastUrlWorkflowRef = useRef<string | undefined>(undefined);
  const pendingWorkflowUrlToStateRef = useRef<string | undefined>(undefined);
  const [isWorkflowSyncPending, setIsWorkflowSyncPending] = useState(false);

  useEffect(() => {
    if (sessionId && chatUrlParams.temp) {
      clearChatParams(["temp"]);
    }
  }, [sessionId, chatUrlParams.temp, clearChatParams]);

  const handleMissingModelParam = useCallback(() => {
    const hasSelectedModel = availableModels.some((model) => model.id === selectedModel);
    const persistentModelId = defaultModel;
    const hasPersistedModel = persistentModelId && availableModels.some((model) => model.id === persistentModelId);
    const modelId = hasPersistedModel ? trustedWireModelId(persistentModelId) : hasSelectedModel ? selectedModel : null;

    if (!modelId) return;

    if (modelId !== selectedModel) {
      void selectModel(modelId, { persist: false });
    }
    lastUrlModelRef.current = modelId;
    mergeChatParams({ model: modelId });
  }, [defaultModel, availableModels, selectedModel, selectModel, mergeChatParams]);

  const handleInvalidModelParam = useCallback(
    (modelParam: string) => {
      const modelExists = availableModels.some((model) => model.id === modelParam);

      if (!modelExists) {
        handleError(new Error("chat-url-invalid-model"), t("chat.url.invalidModel"));
        clearChatParams(["model"]);
        return false;
      }

      const validatedModelId = trustedWireModelId(modelParam);
      if (selectedModel !== validatedModelId) {
        void selectModel(validatedModelId, { persist: false });
      }
      lastUrlModelRef.current = validatedModelId;
      return true;
    },
    [availableModels, handleError, t, clearChatParams, selectedModel, selectModel],
  );

  useEffect(() => {
    if (isLoadingModels) {
      return;
    }

    const modelParam = chatUrlParams.model;

    // Existing sessions do not receive an implicit model. An explicit URL model
    // must still be applied after a hard navigation to /chat/:id.
    if (sessionId && !modelParam) {
      return;
    }

    if (modelParam !== undefined && modelParam === lastUrlModelRef.current) {
      return;
    }

    if (!modelParam) {
      handleMissingModelParam();
      return;
    }

    handleInvalidModelParam(modelParam);
  }, [chatUrlParams.model, isLoadingModels, sessionId, handleMissingModelParam, handleInvalidModelParam]);

  const syncWorkflowParamToState = useCallback(async () => {
    try {
      const workflowIds = parseWorkflowParam(chatUrlParams.workflow);
      const normalizedWorkflowParam = serializeWorkflowParam(workflowIds);

      if (!normalizedWorkflowParam) {
        clearWorkflowSyncState({
          pendingWorkflowUrlToStateRef,
          lastUrlWorkflowRef,
          setIsWorkflowSyncPending,
        });
        return;
      }

      if (normalizedWorkflowParam === lastUrlWorkflowRef.current) {
        return;
      }

      if (isLoadingWorkflows) {
        pendingWorkflowUrlToStateRef.current = normalizedWorkflowParam;
        setIsWorkflowSyncPending(true);
        return;
      }

      const workflowMap = new Map(workflows.map((workflow) => [workflow.id, workflow] as const));
      const validWorkflowIds = workflowIds.filter((workflowId) => workflowMap.has(workflowId));
      const validWorkflowParam = serializeWorkflowParam(validWorkflowIds);

      if (!validWorkflowParam) {
        clearWorkflowSyncState({
          pendingWorkflowUrlToStateRef,
          lastUrlWorkflowRef,
          setIsWorkflowSyncPending,
        });
        clearChatParams(["workflow"]);
        return;
      }

      const targetWorkflowIdSet = new Set(validWorkflowIds);
      const toggleTasks = workflows
        .filter((workflow) => workflow.enabled !== targetWorkflowIdSet.has(workflow.id))
        .map((workflow) => setWorkflowEnabled(workflow.id, targetWorkflowIdSet.has(workflow.id)));
      const hasStateDiff = toggleTasks.length > 0;
      pendingWorkflowUrlToStateRef.current = hasStateDiff ? validWorkflowParam : undefined;
      setIsWorkflowSyncPending(hasStateDiff);
      await Promise.all(toggleTasks);
      pendingWorkflowUrlToStateRef.current = undefined;
      setIsWorkflowSyncPending(false);

      if (validWorkflowParam !== normalizedWorkflowParam) {
        mergeChatParams({ workflow: validWorkflowParam });
        lastUrlWorkflowRef.current = validWorkflowParam;
        return;
      }

      lastUrlWorkflowRef.current = normalizedWorkflowParam;
    } catch (error) {
      pendingWorkflowUrlToStateRef.current = undefined;
      setIsWorkflowSyncPending(false);
      handleError(error, t("chat.parameters.workflows.updateFailed"));
    }
  }, [
    chatUrlParams.workflow,
    workflows,
    isLoadingWorkflows,
    setWorkflowEnabled,
    clearChatParams,
    mergeChatParams,
    handleError,
    t,
  ]);

  useEffect(() => {
    if (sessionId) return;
    // biome-ignore lint/nursery/useReactCompiler: synchronizes the workflow query parameter into chat state after navigation
    void syncWorkflowParamToState();
  }, [sessionId, syncWorkflowParamToState]);

  const syncWorkflowStateToUrl = useCallback(() => {
    if (isLoadingWorkflows) return;

    const enabledWorkflowIds = workflows.filter((candidate) => candidate.enabled).map((candidate) => candidate.id);
    const enabledWorkflowParam = serializeWorkflowParam(enabledWorkflowIds);
    const normalizedCurrentWorkflowParam = serializeWorkflowParam(parseWorkflowParam(chatUrlParams.workflow));
    if (
      syncPendingWorkflowState({
        enabledWorkflowParam,
        normalizedCurrentWorkflowParam,
        pendingWorkflowUrlToStateRef,
        lastUrlWorkflowRef,
      })
    ) {
      return;
    }

    if (!enabledWorkflowParam) {
      if (chatUrlParams.workflow) {
        clearChatParams(["workflow"]);
      }
      clearWorkflowSyncState({
        pendingWorkflowUrlToStateRef,
        lastUrlWorkflowRef,
        setIsWorkflowSyncPending,
      });
      return;
    }

    if (enabledWorkflowParam === lastUrlWorkflowRef.current) {
      return;
    }

    if (chatUrlParams.workflow !== enabledWorkflowParam) {
      mergeChatParams({ workflow: enabledWorkflowParam });
    }
    lastUrlWorkflowRef.current = enabledWorkflowParam;
  }, [chatUrlParams.workflow, workflows, isLoadingWorkflows, mergeChatParams, clearChatParams]);

  useEffect(() => {
    if (sessionId) return;
    syncWorkflowStateToUrl();
  }, [sessionId, syncWorkflowStateToUrl]);

  return { isWorkflowSyncPending };
};

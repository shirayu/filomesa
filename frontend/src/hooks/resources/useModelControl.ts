import { createElement, type ReactNode, useCallback, useMemo, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { useLatestRef } from "@/hooks/useLatestRef";
import { apiClient } from "@/lib/api-client";
import {
  listModelLeasesApiModelsLeasesGet,
  loadModelApiModelsLoadPost,
  unloadModelApiModelsUnloadPost,
} from "@/types/api/sdk.gen";
import type { ModelLeaseResponse } from "@/types/api/types.gen";
import type { WireModelId } from "@/types/semantic-types.gen";
import { useApiErrorHandler } from "../api/useApiErrorHandler";
import {
  DEFAULT_MODEL_STATE,
  ModelControlContext,
  type ModelControlContextValue,
  type ModelState,
  type ModelStates,
} from "./modelControlContext";
import { ownershipStateFor } from "./modelLeaseOwnership";
import { setModelLoadingState } from "./modelLoadingState";
import { createRuntimeOwnerId, type LeaseIntentMap } from "./modelRuntimeOwner";
import { syncModelStates } from "./modelStateSync";
import { useModelLeaseCommands } from "./useModelLeaseCommands";
import { useModelLeaseLifecycle } from "./useModelLeaseLifecycle";
import { useModelLeaseProjection } from "./useModelLeaseProjection";
import { markModelMutation as markModelMutationState } from "./useModelMutationTracker";
import { useModelOperationLease } from "./useModelOperationLease";
import { useModelProviderFailures } from "./useModelProviderFailures";

export const ModelControlProvider = ({ children }: { children: ReactNode }) => {
  const { t } = useTranslation();
  const { handleSuccess, handleError } = useApiErrorHandler("chat");
  const [modelStates, setModelStates] = useState<ModelStates>({});
  const [leases, setLeases] = useState<ModelLeaseResponse[]>([]);
  const { getProviderFailureState, refreshProviderFailures } = useModelProviderFailures();
  const [runtimeOwner] = useState(createRuntimeOwnerId);
  const pendingLeaseModelsRef = useRef<Set<WireModelId>>(new Set());
  const pendingLeaseReleasesRef = useRef<Map<WireModelId, Promise<void>>>(new Map());
  const pendingLeaseAcquiresRef = useRef<Map<WireModelId, Promise<unknown>>>(new Map());
  const leaseIntentsRef = useRef<LeaseIntentMap>(new Map());
  const releaseSuppressedModelsRef = useRef<Set<WireModelId>>(new Set());
  const operationGenerationRef = useRef<Map<WireModelId, number>>(new Map());
  const userLockedModelsRef = useRef<Set<WireModelId>>(new Set());
  const leaseMutationGenerationRef = useRef(0);
  const latestModelMutationGenerationRef = useRef<Map<WireModelId, number>>(new Map());
  const controlRevisionsRef = useRef<Map<WireModelId, number>>(new Map());
  const leasesRef = useLatestRef(leases);

  const markModelMutation = useCallback(
    (modelId: WireModelId) =>
      markModelMutationState(leaseMutationGenerationRef, latestModelMutationGenerationRef, modelId),
    [],
  );

  const applyProjection = useModelLeaseProjection({
    controlRevisionsRef,
    latestMutationGenerationRef: latestModelMutationGenerationRef,
    leaseIntentsRef,
    releaseSuppressedModelsRef,
    setLeases,
  });

  const getModelState = useCallback(
    (modelId: WireModelId): ModelState => {
      const localState = modelStates[modelId] || DEFAULT_MODEL_STATE;
      const ownershipState = ownershipStateFor(leases, modelId, runtimeOwner);
      return {
        ...localState,
        isLocked: ownershipState !== "unlocked",
        ownershipState,
        providerFailureState: getProviderFailureState(modelId),
      };
    },
    [getProviderFailureState, leases, modelStates, runtimeOwner],
  );

  const refreshLeases = useCallback(
    async (targetModelId: WireModelId | null = null): Promise<ModelLeaseResponse[] | null> => {
      const requestGeneration = leaseMutationGenerationRef.current;
      try {
        const response =
          targetModelId === null
            ? await listModelLeasesApiModelsLeasesGet({ client: apiClient })
            : await listModelLeasesApiModelsLeasesGet({ client: apiClient, query: { model_id: targetModelId } });
        const projection = response.data;
        if (!projection) return null;
        applyProjection(projection, targetModelId, requestGeneration);
        return projection.leases;
      } catch (error) {
        handleError(error, t("chat.models.leaseLoadError"));
        return null;
      }
    },
    [applyProjection, handleError, t],
  );

  const setModelLoading = useCallback(
    (modelId: WireModelId, isLoading: boolean) => setModelLoadingState(setModelStates, modelId, isLoading),
    [],
  );

  const loadModel = useCallback(
    async (modelId: WireModelId, onModelLoaded?: () => void) => {
      setModelLoading(modelId, true);

      try {
        await loadModelApiModelsLoadPost({
          client: apiClient,
          body: { model_id: modelId },
        });
        handleSuccess(t("chat.models.loadSuccess", { model: modelId }));
        onModelLoaded?.();
        setModelStates((prev) => ({
          ...prev,
          [modelId]: {
            isOn: true,
            isLocked: false,
            ownershipState: "unlocked",
            isLoading: false,
            providerFailureState: null,
          },
        }));
        return true;
      } catch (error) {
        handleError(error, t("chat.models.loadError", { model: modelId }));
        setModelStates((prev) => ({
          ...prev,
          [modelId]: { ...DEFAULT_MODEL_STATE },
        }));
        return false;
      }
    },
    [handleError, handleSuccess, setModelLoading, t],
  );

  const unloadModel = useCallback(
    async (modelId: WireModelId) => {
      let unloadSucceeded = false;
      setModelLoading(modelId, true);

      try {
        const response = await unloadModelApiModelsUnloadPost({
          client: apiClient,
          body: { model_id: modelId },
        });
        if (response.data?.blocked_by_active_lease) {
          handleError(
            new Error("blocked_by_active_lease"),
            t("chat.models.unloadBlockedByActiveLease", { model: modelId }),
          );
        } else if (response.data?.success) {
          handleSuccess(t("chat.models.unloadSuccess", { model: modelId }));
          unloadSucceeded = true;
        }
      } catch (error) {
        handleError(error, t("chat.models.unloadError", { model: modelId }));
      }

      setModelStates((prev) => ({
        ...prev,
        [modelId]: unloadSucceeded
          ? { ...DEFAULT_MODEL_STATE }
          : { ...(prev[modelId] || DEFAULT_MODEL_STATE), isLoading: false },
      }));
    },
    [handleError, handleSuccess, setModelLoading, t],
  );

  const toggleModelPower = useCallback(
    async (modelId: WireModelId, onModelLoaded?: () => void) => {
      const currentState = getModelState(modelId);
      if (currentState.isLocked) {
        return;
      }

      if (currentState.isOn) {
        await unloadModel(modelId);
      } else {
        await loadModel(modelId, onModelLoaded);
      }
    },
    [getModelState, loadModel, unloadModel],
  );

  const {
    reacquireLease,
    acquireModelLease,
    acquireLeaseForOperation,
    releaseCurrentTabModelLease,
    releaseLeaseForOperation,
    releaseAllLeases,
    applyLeaseResponse,
    getControlRevision,
  } = useModelLeaseCommands({
    runtimeOwner,
    leasesRef,
    controlRevisionsRef,
    leaseIntentsRef,
    releaseSuppressedModelsRef,
    operationGenerationRef,
    userLockedModelsRef,
    pendingLeaseModelsRef,
    pendingLeaseReleasesRef,
    pendingLeaseAcquiresRef,
    leaseMutationGenerationRef,
    markModelMutation,
    setLeases,
    setModelLoading,
    getModelState,
    applyProjection,
    refreshLeases,
    handleError,
    t,
  });

  const syncWithRunningModels = useCallback(
    (runningModels: Set<WireModelId>) => setModelStates((previous) => syncModelStates(previous, runningModels)),
    [],
  );

  const runWithModelLease = useModelOperationLease({
    getModelState,
    loadModel,
    acquireLease: acquireLeaseForOperation,
    releaseLease: releaseLeaseForOperation,
    getOperationGeneration: (modelId) => operationGenerationRef.current.get(modelId) ?? 0,
    shouldKeepLease: (modelId) => userLockedModelsRef.current.has(modelId),
  });

  useModelLeaseLifecycle({
    runtimeOwner,
    leasesRef,
    leaseIntentsRef,
    releaseSuppressedModelsRef,
    leaseMutationGenerationRef,
    refreshLeases,
    reacquireLease,
    applyLeaseResponse,
    getControlRevision,
    refreshProviderFailures,
  });

  const value = useMemo<ModelControlContextValue>(
    () => ({
      getModelState,
      toggleModelPower,
      acquireModelLease,
      releaseCurrentTabModelLease,
      releaseAllModelLeases: releaseAllLeases,
      syncWithRunningModels,
      runWithModelLease,
    }),
    [
      acquireModelLease,
      getModelState,
      releaseAllLeases,
      releaseCurrentTabModelLease,
      runWithModelLease,
      syncWithRunningModels,
      toggleModelPower,
    ],
  );

  return createElement(ModelControlContext.Provider, { value }, children);
};

export { useModelControl } from "./modelControlContext";

import { type Dispatch, type RefObject, type SetStateAction, useCallback } from "react";
import { v4 as uuidv4 } from "uuid";
import { normalizeApiError } from "@/hooks/api/apiError";
import { apiClient } from "@/lib/api-client";
import { crossTabEventService } from "@/services/crossTabEventBus";
import { CROSS_TAB_EVENT_TYPE } from "@/services/crossTabEvents";
import { SERVER_ERROR_CODE } from "@/types/api/contracts.gen";
import {
  acquireModelLeaseApiModelsLeasesPost,
  releaseModelLeaseApiModelsLeasesLeaseIdDelete,
} from "@/types/api/sdk.gen";
import type { ListModelLeasesResponse, ModelLeaseResponse } from "@/types/api/types.gen";
import type { WireModelId } from "@/types/semantic-types.gen";
import type { TranslationFunction } from "@/types/translation";
import type { ModelState } from "./modelControlContext";
import { useModelLeaseReleaseAll } from "./useModelLeaseReleaseAll";

interface UseModelLeaseCommandsParams {
  runtimeOwner: string;
  leasesRef: RefObject<ModelLeaseResponse[]>;
  controlRevisionsRef: RefObject<Map<WireModelId, number>>;
  leaseIntentsRef: RefObject<Map<WireModelId, number>>;
  releaseSuppressedModelsRef: RefObject<Set<WireModelId>>;
  operationGenerationRef: RefObject<Map<WireModelId, number>>;
  userLockedModelsRef: RefObject<Set<WireModelId>>;
  pendingLeaseModelsRef: RefObject<Set<WireModelId>>;
  pendingLeaseReleasesRef: RefObject<Map<WireModelId, Promise<void>>>;
  pendingLeaseAcquiresRef: RefObject<Map<WireModelId, Promise<unknown>>>;
  leaseMutationGenerationRef: RefObject<number>;
  markModelMutation: (modelId: WireModelId) => number;
  setLeases: Dispatch<SetStateAction<ModelLeaseResponse[]>>;
  setModelLoading: (modelId: WireModelId, isLoading: boolean) => void;
  getModelState: (modelId: WireModelId) => ModelState;
  applyProjection: (
    projection: ListModelLeasesResponse,
    targetModelId: WireModelId | null,
    requestGeneration: number,
  ) => ReadonlySet<WireModelId>;
  refreshLeases: (targetModelId?: WireModelId | null) => Promise<ModelLeaseResponse[] | null>;
  handleError: (error: unknown, message: string) => void;
  t: TranslationFunction;
}

const createCommandId = (): string => uuidv4();

type AcquireLeaseOutcome = "acquired" | "conflict" | "failed";
type AcquireLeaseResult = { outcome: AcquireLeaseOutcome; lease?: ModelLeaseResponse };

export const useModelLeaseCommands = ({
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
}: UseModelLeaseCommandsParams) => {
  // biome-ignore lint/correctness/useExhaustiveDependencies: ref containers are stable manager state; mutable contents must not recreate the command.
  const performAcquireLease = useCallback(
    async (modelId: WireModelId, expectedControlRevision: number | undefined): Promise<AcquireLeaseResult> => {
      if (pendingLeaseModelsRef.current.has(modelId)) return { outcome: "failed" };
      releaseSuppressedModelsRef.current.delete(modelId);
      const requestGeneration = markModelMutation(modelId);
      pendingLeaseModelsRef.current.add(modelId);
      setModelLoading(modelId, true);
      try {
        const response = await acquireModelLeaseApiModelsLeasesPost({
          client: apiClient,
          body: {
            model_id: modelId,
            // lint: primitive-type-exempt - generated model-lease owner transport field is validated by the backend contract
            owner_id: runtimeOwner,
            // lint: primitive-type-exempt - generated model-lease command transport field is validated by the backend contract
            command_id: createCommandId(),
            ...(expectedControlRevision === undefined ? {} : { expected_control_revision: expectedControlRevision }),
          },
        });
        if (!response.data) return { outcome: "failed" };
        const acceptedModelIds = applyProjection(
          {
            leases: [response.data],
            controls: [{ model_id: modelId, control_revision: response.data.control_revision }],
          },
          modelId,
          requestGeneration,
        );
        if (!acceptedModelIds.has(modelId)) return { outcome: "failed" };
        // biome-ignore lint/nursery/useReactCompiler: Biome 2.6.11 misreads the dependencies of a callback that contains try/finally
        leaseIntentsRef.current.set(modelId, response.data.control_revision);
        crossTabEventService.publish({ type: CROSS_TAB_EVENT_TYPE.MODEL_LEASES_CHANGED, payload: { modelId } });
        return { outcome: "acquired", lease: response.data };
      } catch (error) {
        if (normalizeApiError(error).code === SERVER_ERROR_CODE.MODEL_LEASE_CONTROL_REVISION_CONFLICT) {
          return { outcome: "conflict" };
        }
        handleError(error, t("chat.models.lockError", { model: modelId }));
        return { outcome: "failed" };
      } finally {
        pendingLeaseModelsRef.current.delete(modelId);
        setModelLoading(modelId, false);
      }
    },
    [
      applyProjection,
      handleError,
      markModelMutation,
      pendingLeaseModelsRef,
      pendingLeaseReleasesRef,
      releaseSuppressedModelsRef,
      runtimeOwner,
      setModelLoading,
      t,
    ],
  );

  const runAcquireLease = useCallback(
    async (modelId: WireModelId, expectedControlRevision: number | undefined): Promise<AcquireLeaseResult> => {
      const pendingAcquire = pendingLeaseAcquiresRef.current.get(modelId);
      if (pendingAcquire) return pendingAcquire as Promise<AcquireLeaseResult>;
      await pendingLeaseReleasesRef.current.get(modelId);
      const request = performAcquireLease(modelId, expectedControlRevision);
      pendingLeaseAcquiresRef.current.set(modelId, request);
      try {
        return await request;
      } finally {
        pendingLeaseAcquiresRef.current.delete(modelId);
      }
    },
    [pendingLeaseAcquiresRef, pendingLeaseReleasesRef, performAcquireLease],
  );

  const acquireLease = useCallback(
    async (modelId: WireModelId): Promise<boolean> => {
      const result = await runAcquireLease(modelId, undefined);
      return (
        result.outcome === "acquired" ||
        leasesRef.current.some((lease) => lease.model_id === modelId && lease.owner_id === runtimeOwner)
      );
    },
    [leasesRef, runAcquireLease, runtimeOwner],
  );

  const acquireLeaseForOperation = useCallback(
    async (modelId: WireModelId): Promise<{ lease: ModelLeaseResponse; acquired: boolean } | null> => {
      const pendingRelease = pendingLeaseReleasesRef.current.get(modelId);
      if (pendingRelease) await pendingRelease;
      const existing = releaseSuppressedModelsRef.current.has(modelId)
        ? undefined
        : leasesRef.current.find((lease) => lease.model_id === modelId && lease.owner_id === runtimeOwner);
      if (existing) return { lease: existing, acquired: false };
      const result = await runAcquireLease(modelId, undefined);
      return result.outcome === "acquired" && result.lease ? { lease: result.lease, acquired: true } : null;
    },
    [leasesRef, pendingLeaseReleasesRef, releaseSuppressedModelsRef, runAcquireLease, runtimeOwner],
  );

  const reacquireLease = useCallback(
    async (modelId: WireModelId, expectedControlRevision: number): Promise<AcquireLeaseOutcome> =>
      (await runAcquireLease(modelId, expectedControlRevision)).outcome,
    [runAcquireLease],
  );

  // biome-ignore lint/correctness/useExhaustiveDependencies: ref containers are stable manager state; mutable contents must not recreate the command.
  const releaseCurrentTabLease = useCallback(
    async (modelId: WireModelId, lease: ModelLeaseResponse) => {
      releaseSuppressedModelsRef.current.add(modelId);
      // biome-ignore lint/nursery/useReactCompiler: Biome 2.6.11 misreads the dependencies of a callback that contains try/finally
      leaseIntentsRef.current.delete(modelId);
      markModelMutation(modelId);
      pendingLeaseModelsRef.current.add(modelId);
      let finishRelease!: () => void;
      const releaseComplete = new Promise<void>((resolve) => (finishRelease = resolve));
      pendingLeaseReleasesRef.current.set(modelId, releaseComplete);
      setModelLoading(modelId, true);
      try {
        const response = await releaseModelLeaseApiModelsLeasesLeaseIdDelete({
          client: apiClient,
          path: {
            // lint: primitive-type-exempt - generated model-lease identity transport field is validated by the backend contract
            lease_id: lease.lease_id,
          },
          query: {
            model_id: modelId,
            // lint: primitive-type-exempt - generated model-lease owner transport field is validated by the backend contract
            owner_id: runtimeOwner,
          },
        });
        if (!response.data?.released) return;
        setLeases((previous) => previous.filter((entry) => entry.lease_id !== lease.lease_id));
        crossTabEventService.publish({ type: CROSS_TAB_EVENT_TYPE.MODEL_LEASES_CHANGED, payload: { modelId } });
      } catch (error) {
        handleError(error, t("chat.models.unlockError", { model: modelId }));
      } finally {
        pendingLeaseModelsRef.current.delete(modelId);
        pendingLeaseReleasesRef.current.delete(modelId);
        finishRelease();
        setModelLoading(modelId, false);
      }
    },
    [
      handleError,
      markModelMutation,
      pendingLeaseReleasesRef,
      pendingLeaseModelsRef,
      runtimeOwner,
      setLeases,
      setModelLoading,
      t,
    ],
  );

  const releaseAllLeases = useModelLeaseReleaseAll({
    leasesRef,
    controlRevisionsRef,
    leaseIntentsRef,
    pendingLeaseModelsRef,
    operationGenerationRef,
    userLockedModelsRef,
    releaseSuppressedModelsRef,
    markModelMutation,
    setModelLoading,
    refreshLeases,
    handleError,
    t,
  });

  const acquireModelLease = useCallback(
    async (modelId: WireModelId) => {
      if (!getModelState(modelId).isOn) return;
      userLockedModelsRef.current.add(modelId);
      if (!(await acquireLease(modelId))) userLockedModelsRef.current.delete(modelId);
    },
    [acquireLease, getModelState, userLockedModelsRef],
  );
  const releaseCurrentTabModelLease = useCallback(
    async (modelId: WireModelId) => {
      userLockedModelsRef.current.delete(modelId);
      operationGenerationRef.current.set(modelId, (operationGenerationRef.current.get(modelId) ?? 0) + 1);
      const currentLease = leasesRef.current.find(
        (lease) => lease.model_id === modelId && lease.owner_id === runtimeOwner,
      );
      if (currentLease) await releaseCurrentTabLease(modelId, currentLease);
    },
    [leasesRef, operationGenerationRef, releaseCurrentTabLease, runtimeOwner, userLockedModelsRef],
  );
  const releaseLeaseForOperation = useCallback(
    (modelId: WireModelId, lease: ModelLeaseResponse) =>
      userLockedModelsRef.current.has(modelId) ? Promise.resolve() : releaseCurrentTabLease(modelId, lease),
    [releaseCurrentTabLease, userLockedModelsRef],
  );
  const applyLeaseResponse = useCallback(
    (lease: ModelLeaseResponse, requestGeneration = leaseMutationGenerationRef.current) => {
      applyProjection(
        { leases: [lease], controls: [{ model_id: lease.model_id, control_revision: lease.control_revision }] },
        lease.model_id,
        requestGeneration,
      );
    },
    // biome-ignore lint/nursery/useReactCompiler: Biome 2.6.11 misses a dependency read by a default parameter
    [applyProjection, leaseMutationGenerationRef],
  );
  const getControlRevision = useCallback(
    (modelId: WireModelId) => controlRevisionsRef.current.get(modelId),
    [controlRevisionsRef],
  );

  return {
    acquireLease,
    acquireLeaseForOperation,
    reacquireLease,
    acquireModelLease,
    releaseCurrentTabModelLease,
    releaseLeaseForOperation,
    releaseAllLeases,
    applyLeaseResponse,
    getControlRevision,
  };
};

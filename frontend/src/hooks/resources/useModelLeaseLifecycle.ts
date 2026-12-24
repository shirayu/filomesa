import { type RefObject, useCallback, useEffect, useRef } from "react";
import { normalizeApiError } from "@/hooks/api/apiError";
import { apiClient } from "@/lib/api-client";
import { crossTabEventService } from "@/services/crossTabEventBus";
import { CROSS_TAB_EVENT_TYPE } from "@/services/crossTabEvents";
import { SERVER_ERROR_CODE } from "@/types/api/contracts.gen";
import {
  releaseModelLeaseApiModelsLeasesLeaseIdDelete,
  renewModelLeaseApiModelsLeasesLeaseIdPatch,
} from "@/types/api/sdk.gen";
import type { ModelLeaseResponse } from "@/types/api/types.gen";
import type { WireModelId } from "@/types/semantic-types.gen";

// The app-global ModelLeaseManager renews a lease well inside the backend's
// 60s DB-clock TTL so that a missed renewal round-trip still leaves margin
// before expiry.
const MODEL_LEASE_RENEWAL_INTERVAL_MS = 15_000;

interface UseModelLeaseLifecycleParams {
  runtimeOwner: string;
  leasesRef: RefObject<ModelLeaseResponse[]>;
  leaseIntentsRef: RefObject<Map<WireModelId, number>>;
  releaseSuppressedModelsRef: RefObject<Set<WireModelId>>;
  leaseMutationGenerationRef: RefObject<number>;
  refreshLeases: (targetModelId?: WireModelId | null) => Promise<ModelLeaseResponse[] | null>;
  reacquireLease: (
    modelId: WireModelId,
    expectedControlRevision: number,
  ) => Promise<"acquired" | "conflict" | "failed">;
  applyLeaseResponse: (lease: ModelLeaseResponse, requestGeneration: number) => void;
  getControlRevision: (modelId: WireModelId) => number | undefined;
  refreshProviderFailures: () => Promise<void>;
}

const reconcileLeaseProjection = async ({
  leaseIntentsRef,
  reacquireLease,
  refreshLeases,
  refreshProviderFailures,
  releaseSuppressedModelsRef,
  renewOwnedLeases,
  runtimeOwner,
  getControlRevision,
}: Pick<
  UseModelLeaseLifecycleParams,
  | "leaseIntentsRef"
  | "reacquireLease"
  | "refreshLeases"
  | "refreshProviderFailures"
  | "releaseSuppressedModelsRef"
  | "runtimeOwner"
  | "getControlRevision"
> & { renewOwnedLeases: (leases?: ModelLeaseResponse[]) => Promise<void> }): Promise<void> => {
  void refreshProviderFailures();
  const projection = await refreshLeases();
  if (projection === null) return;

  const activeOwnedLeases = projection.filter((lease) => lease.owner_id === runtimeOwner);
  await renewOwnedLeases(activeOwnedLeases);

  const expiredOwnedModels = [...leaseIntentsRef.current.entries()].filter(
    ([modelId]) =>
      !activeOwnedLeases.some((lease) => lease.model_id === modelId) &&
      !releaseSuppressedModelsRef.current.has(modelId),
  );
  for (const [modelId, controlRevision] of expiredOwnedModels) {
    const projectionRevision = getControlRevision(modelId);
    if (projectionRevision !== undefined && projectionRevision !== controlRevision) {
      leaseIntentsRef.current.delete(modelId);
      continue;
    }
    const reacquireOutcome = await reacquireLease(modelId, controlRevision);
    if (reacquireOutcome === "conflict") {
      await refreshLeases(modelId);
    }
  }

  if (expiredOwnedModels.length > 0) await refreshLeases();
};

/**
 * Owns the frontend_lifecycle rows of runtime-contract.json that a feature
 * hook must never implement: app-global renewal, focus/visibility
 * reconciliation, and best-effort release on logout/tab-close. Only
 * ModelControlProvider mounts this; route changes and feature unmounts do
 * not start or stop it.
 */
export const useModelLeaseLifecycle = ({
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
}: UseModelLeaseLifecycleParams): void => {
  const initialProjectionStartedRef = useRef(false);
  useEffect(() => {
    if (initialProjectionStartedRef.current) return;
    initialProjectionStartedRef.current = true;
    void refreshLeases();
    void refreshProviderFailures();
  }, [refreshLeases, refreshProviderFailures]);

  const renewOwnedLeases = useCallback(
    async (ownedLeases = leasesRef.current.filter((lease) => lease.owner_id === runtimeOwner)) => {
      const renewableLeases = ownedLeases.filter((lease) => !releaseSuppressedModelsRef.current.has(lease.model_id));
      for (const lease of renewableLeases) {
        const requestGeneration = leaseMutationGenerationRef.current;
        try {
          const response = await renewModelLeaseApiModelsLeasesLeaseIdPatch({
            client: apiClient,
            path: {
              // lint: primitive-type-exempt - generated model-lease identity transport field is validated by the backend contract
              lease_id: lease.lease_id,
            },
            query: {
              model_id: lease.model_id,
              // lint: primitive-type-exempt - generated model-lease owner transport field is validated by the backend contract
              owner_id: runtimeOwner,
            },
          });
          if (response.data) {
            applyLeaseResponse(response.data, requestGeneration);
          }
        } catch (error) {
          const normalized = normalizeApiError(error);
          if (
            normalized.status === 404 ||
            normalized.code === SERVER_ERROR_CODE.MODEL_LEASE_CONTROL_REVISION_CONFLICT
          ) {
            await refreshLeases(lease.model_id);
          }
          // A failed renewal does not extend the lease; the backend DB clock
          // TTL remains authoritative and the next tick or a focus/visibility
          // reacquire will recover the projection.
        }
      }
    },
    [
      applyLeaseResponse,
      leaseMutationGenerationRef,
      // biome-ignore lint/nursery/useReactCompiler: the listed value is stable, and useExhaustiveDependencies requires listing it
      leasesRef,
      refreshLeases,
      releaseSuppressedModelsRef,
      runtimeOwner,
    ],
  );

  useEffect(() => {
    // lint: singleton-effect-exempt - ModelControlProvider is the app-global ModelLeaseManager
    const intervalId = setInterval(() => {
      void renewOwnedLeases();
      void refreshProviderFailures();
    }, MODEL_LEASE_RENEWAL_INTERVAL_MS);

    return () => {
      clearInterval(intervalId);
    };
  }, [renewOwnedLeases, refreshProviderFailures]);

  // Focus/visibility return reconciles the projection from the backend instead
  // of trusting a possibly-expired local lease view (background suspension can
  // exceed the DB-clock TTL while unobserved).
  const reconciliationRef = useRef<Promise<void> | null>(null);

  useEffect(() => {
    const reacquireOnReturn = () => {
      if (document.visibilityState !== "visible" || reconciliationRef.current !== null) {
        return;
      }

      const reconciliation = reconcileLeaseProjection({
        leaseIntentsRef,
        reacquireLease,
        refreshLeases,
        refreshProviderFailures,
        releaseSuppressedModelsRef,
        renewOwnedLeases,
        runtimeOwner,
        getControlRevision,
      })
        .catch(() => {
          // A failed reconciliation leaves the backend TTL authoritative and
          // allows the next focus/visibility event to retry.
        })
        .finally(() => {
          reconciliationRef.current = null;
        });
      reconciliationRef.current = reconciliation;
      void reconciliation;
    };

    // lint: singleton-effect-exempt - ModelControlProvider is the app-global ModelLeaseManager
    document.addEventListener("visibilitychange", reacquireOnReturn);
    // lint: singleton-effect-exempt - ModelControlProvider is the app-global ModelLeaseManager
    window.addEventListener("focus", reacquireOnReturn);

    return () => {
      document.removeEventListener("visibilitychange", reacquireOnReturn);
      window.removeEventListener("focus", reacquireOnReturn);
    };
  }, [
    leaseIntentsRef,
    reacquireLease,
    refreshLeases,
    refreshProviderFailures,
    releaseSuppressedModelsRef,
    renewOwnedLeases,
    runtimeOwner,
    getControlRevision,
  ]);

  // Explicit unlock, logout, and tab/page teardown release only this runtime
  // owner's leases on a best-effort basis; correctness after communication
  // loss remains the backend TTL's responsibility (runtime-contract.json
  // frontend_lifecycle rows: explicit-unlock, logout, tab-close).
  useEffect(() => {
    const releaseAllOwnedLeasesBestEffort = () => {
      for (const modelId of leaseIntentsRef.current.keys()) {
        releaseSuppressedModelsRef.current.add(modelId);
      }
      leaseIntentsRef.current.clear();
      for (const lease of leasesRef.current) {
        if (lease.owner_id !== runtimeOwner) {
          continue;
        }
        releaseSuppressedModelsRef.current.add(lease.model_id);
        void releaseModelLeaseApiModelsLeasesLeaseIdDelete({
          client: apiClient,
          path: {
            // lint: primitive-type-exempt - generated model-lease identity transport field is validated by the backend contract
            lease_id: lease.lease_id,
          },
          query: {
            model_id: lease.model_id,
            // lint: primitive-type-exempt - generated model-lease owner transport field is validated by the backend contract
            owner_id: runtimeOwner,
          },
        }).catch(() => {
          // Best-effort: a lost release leaves the backend DB-clock TTL as the
          // sole authority for eventual lock removal.
        });
      }
    };

    // lint: singleton-effect-exempt - ModelControlProvider is the app-global ModelLeaseManager
    const unsubscribeLogout = crossTabEventService.subscribe(CROSS_TAB_EVENT_TYPE.AUTH_LOGOUT, () => {
      releaseAllOwnedLeasesBestEffort();
    });
    // lint: singleton-effect-exempt - ModelControlProvider is the app-global ModelLeaseManager
    window.addEventListener("pagehide", releaseAllOwnedLeasesBestEffort);

    return () => {
      unsubscribeLogout();
      window.removeEventListener("pagehide", releaseAllOwnedLeasesBestEffort);
    };
  }, [leasesRef, leaseIntentsRef, releaseSuppressedModelsRef, runtimeOwner]);

  useEffect(() => {
    const unsubscribe = crossTabEventService.subscribe(CROSS_TAB_EVENT_TYPE.MODEL_LEASES_CHANGED, (event) => {
      void refreshLeases(event.payload.modelId);
    });
    return unsubscribe;
  }, [refreshLeases]);
};

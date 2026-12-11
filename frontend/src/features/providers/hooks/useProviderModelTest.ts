import { type Dispatch, type SetStateAction, useEffect, useRef } from "react";
import { useTranslation } from "react-i18next";
import { useApiErrorHandler } from "@/hooks/api/useApiErrorHandler";
import { apiClient } from "@/lib/api-client";
import { testProviderDraftModelApiAdminProvidersTestsPost } from "@/types/api/sdk.gen";
import type { LlamaSwapCompatibility, ProviderDraftModelTestRequestWritable } from "@/types/api/types.gen";
import { ClientDetailedError } from "@/types/errors";
import type { DurationSeconds } from "@/types/semantic-types.gen";
import type { ModelTestState } from "../components/ProviderModelTestSection";

// Fields whose change makes a completed check describe a different connection. Presentation-only
// fields (e.g. provider name) are intentionally absent.
export interface ProviderConnectionFields {
  providerType: string;
  baseUrl: string;
  managementUrl: string;
  apiKey: string;
  timeoutSeconds: DurationSeconds;
}

const CONNECTION_FIELD_KEYS = [
  "providerType",
  "baseUrl",
  "managementUrl",
  "apiKey",
  "timeoutSeconds",
] as const satisfies readonly (keyof ProviderConnectionFields)[];

interface UseProviderModelTestOptions {
  open: boolean;
  sessionVersion: number;
  isCurrentSession: (sessionVersion: number) => boolean;
  connection: ProviderConnectionFields;
  buildRequest: () => ProviderDraftModelTestRequestWritable;
  setModelTestState: Dispatch<SetStateAction<ModelTestState>>;
}

export const useProviderModelTest = ({
  open,
  sessionVersion,
  isCurrentSession,
  connection,
  buildRequest,
  setModelTestState,
}: UseProviderModelTestOptions) => {
  const { t } = useTranslation();
  const { handleError, handleSuccess, extractErrorMessage } = useApiErrorHandler("settings");

  // The draft epoch and request generation are the authority for accepting a response.
  const epochRef = useRef(0);
  const generationRef = useRef(0);
  const previousConnectionRef = useRef(connection);

  useEffect(() => {
    const previous = previousConnectionRef.current;
    previousConnectionRef.current = connection;
    if (CONNECTION_FIELD_KEYS.every((key) => previous[key] === connection[key])) {
      return;
    }
    epochRef.current += 1;
    setModelTestState({ status: "idle" });
  }, [connection, setModelTestState]);

  const isCurrentRequest = (requestSessionVersion: number, epoch: number, generation: number) =>
    open &&
    isCurrentSession(requestSessionVersion) &&
    epochRef.current === epoch &&
    generationRef.current === generation;

  const handleModelTestError = (
    error: unknown,
    isCurrent: () => boolean,
    compatibility: LlamaSwapCompatibility | null = null,
  ) => {
    if (!isCurrent()) {
      return;
    }

    const message = extractErrorMessage(error, t("providers.connectionCheck.error"));
    const text = typeof message === "string" ? message : message.message;
    setModelTestState({ status: "error", message: text, compatibility });
    handleError(error, t("providers.connectionCheck.error"));
  };

  const handleModelTestResponse = (
    response: Awaited<ReturnType<typeof testProviderDraftModelApiAdminProvidersTestsPost>>,
    isCurrent: () => boolean,
  ) => {
    if (!isCurrent()) {
      return;
    }

    const compatibility = response.data?.llama_swap_compatibility ?? null;

    if (response.data?.model_test_status === "error") {
      const code = response.data.model_test_error_code;
      handleModelTestError(
        code
          ? new ClientDetailedError(code, t("providers.connectionCheck.error"))
          : new Error(t("providers.connectionCheck.error")),
        isCurrent,
        compatibility,
      );
      return;
    }

    const models = response.data?.models ?? [];
    const warnings = response.data?.warnings ?? [];
    if (warnings.length > 0) {
      setModelTestState({ status: "partial", models, warningCount: warnings.length, compatibility });
      return;
    }

    if (models.length === 0) {
      setModelTestState({ status: "empty", compatibility });
      handleSuccess(t("providers.connectionCheck.empty"));
      return;
    }

    setModelTestState({ status: "success", models, compatibility });
    handleSuccess(t("providers.connectionCheck.resultCount", { count: models.length }));
  };

  const handleTestModels = async () => {
    const requestSessionVersion = sessionVersion;
    const epoch = epochRef.current;
    generationRef.current += 1;
    const generation = generationRef.current;
    const isCurrent = () => isCurrentRequest(requestSessionVersion, epoch, generation);
    setModelTestState({ status: "loading" });
    try {
      const response = await testProviderDraftModelApiAdminProvidersTestsPost({
        client: apiClient,
        body: buildRequest(),
      });
      handleModelTestResponse(response, isCurrent);
    } catch (error) {
      handleModelTestError(error, isCurrent);
    }
  };

  return { handleTestModels };
};

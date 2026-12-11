import { useCallback, useEffect, useMemo, useState } from "react";
import { removeLegacyWorkflowPinnedPreference } from "@/services/storage";
import type { SessionId, WorkflowId } from "@/types/semantic-types.gen";
import { createChatBoundaryKeyForSessionState } from "../shared/chatBoundaryKey";
import { normalizeRowsValue } from "./inputValidation";
import { resolveWorkflowInputValues } from "./inputValues";
import type { JsonObject, JsonValue, WorkflowDefinition } from "./types";
import { getEffectiveWorkflowEnabled } from "./workflowComposerVisibility";

type SessionWorkflowOverride = { enabled?: boolean; inputs?: JsonObject };
type StoredOverrides = { sessionKey: string; values: Record<string, SessionWorkflowOverride> };
type WorkflowInputs = NonNullable<WorkflowDefinition["inputs"]>;

const resolveInputDefinition = (
  name: string,
  definition: WorkflowInputs[string],
  overrides: JsonObject | undefined,
  resolved: JsonObject,
): WorkflowInputs[string] => {
  if (definition.type === "rows") {
    const inputValue = overrides?.[name] ?? definition.default;
    const normalized = normalizeRowsValue(
      inputValue,
      definition.columns.map((column) => column.name),
      definition.columns,
    );
    return { ...definition, default: normalized.valid ? normalized.value : definition.default };
  }
  const value = resolved[name];
  if (definition.type === "boolean") {
    return { ...definition, default: typeof value === "boolean" ? value : definition.default };
  }
  return { ...definition, default: typeof value === "string" ? value : definition.default };
};

const resolveInputDefinitions = (
  definitions: WorkflowInputs,
  overrides: JsonObject | undefined,
  resolved: JsonObject,
): WorkflowInputs => {
  const result: WorkflowInputs = { ...definitions };
  for (const [name, definition] of Object.entries(definitions)) {
    result[name] = resolveInputDefinition(name, definition, overrides, resolved);
  }
  return result;
};

export const useWorkflowSessionState = (
  currentSessionId: SessionId | undefined,
  isTempMode: boolean,
  workflows: readonly WorkflowDefinition[],
) => {
  const sessionKey = createChatBoundaryKeyForSessionState({ isTempMode, currentSessionId });
  const [stored, setStored] = useState<StoredOverrides>({ sessionKey, values: {} });
  const overrides = stored.sessionKey === sessionKey ? stored.values : {};

  useEffect(() => {
    setStored((current) => (current.sessionKey === sessionKey ? current : { sessionKey, values: {} }));
  }, [sessionKey]);

  useEffect(() => removeLegacyWorkflowPinnedPreference(), []);

  const setEnabled = useCallback(
    (workflowId: WorkflowId, enabled: boolean) => {
      setStored((current) => {
        const values = current.sessionKey === sessionKey ? current.values : {};
        return { sessionKey, values: { ...values, [workflowId]: { ...values[workflowId], enabled } } };
      });
    },
    [sessionKey],
  );

  const setInput = useCallback(
    (workflowId: WorkflowId, name: string, value: JsonValue) => {
      setStored((current) => {
        const values = current.sessionKey === sessionKey ? current.values : {};
        const existing = values[workflowId] ?? {};
        return {
          sessionKey,
          values: { ...values, [workflowId]: { ...existing, inputs: { ...existing.inputs, [name]: value } } },
        };
      });
    },
    [sessionKey],
  );

  const reset = useCallback(
    (workflowId: WorkflowId) => {
      setStored((current) => {
        const values = current.sessionKey === sessionKey ? current.values : {};
        const next = { ...values };
        delete next[workflowId];
        return { sessionKey, values: next };
      });
    },
    [sessionKey],
  );

  const runtimeWorkflows = useMemo(
    () =>
      workflows.map((workflow) => {
        const override = overrides[workflow.id];
        if (!override) {
          return {
            ...workflow,
            persistedEnabled: workflow.enabled,
            enabled: getEffectiveWorkflowEnabled(workflow.enabled),
          };
        }
        const resolved = resolveWorkflowInputValues(workflow, override.inputs ?? {});
        return {
          ...workflow,
          persistedEnabled: workflow.enabled,
          enabled: getEffectiveWorkflowEnabled(workflow.enabled, override.enabled),
          ...(workflow.inputs ? { inputs: resolveInputDefinitions(workflow.inputs, override.inputs, resolved) } : {}),
        };
      }),
    [overrides, workflows],
  );

  return {
    sessionKey,
    overrides,
    runtimeWorkflows,
    setEnabled,
    setInput,
    reset,
  };
};

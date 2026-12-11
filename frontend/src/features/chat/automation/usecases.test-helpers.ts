import { parseUserId } from "@/types/semantic-types.gen";
import { WORKFLOW_STEP_TYPE, WORKFLOW_TRIGGER_TYPE } from "@/types/workflow/contracts.gen";

export const USER_ID = parseUserId("00000000-0000-4000-8000-000000000003");

// Fixed UUID v4 values for test fixtures (deterministic, not random)
export const TEST_WORKFLOW_IDS = {
  DEFAULT: "00000000-0000-4000-8000-000000000001",
  DUPLICATE: "00000000-0000-4000-8000-000000000002",
  UPDATE_TARGET: "00000000-0000-4000-8000-000000000003",
  DELETE_TARGET: "00000000-0000-4000-8000-000000000004",
  TOGGLE_TARGET: "00000000-0000-4000-8000-000000000005",
  UNSUPPORTED_STEP: "00000000-0000-4000-8000-000000000006",
  INVALID_WHEN: "00000000-0000-4000-8000-000000000007",
  SCOPE_A: "00000000-0000-4000-8000-000000000008",
  SCOPE_B: "00000000-0000-4000-8000-000000000009",
  INVALID_SCHEMA: "00000000-0000-4000-8000-00000000000a",
  SUPPORTED_V1: "00000000-0000-4000-8000-00000000000b",
  UNSUPPORTED_V2: "00000000-0000-4000-8000-00000000000c",
  IMPORT_EXPORT: "00000000-0000-4000-8000-00000000000d",
  MISSING_REQUIRED: "00000000-0000-4000-8000-00000000000e",
} as const;

export const createWorkflowInput = (id: string, overrides?: Record<string, unknown>): Record<string, unknown> => {
  const { trigger, when, steps, ...workflowOverrides } = overrides ?? {};
  return {
    schema_version: 4,
    id,
    name: `workflow-${id}-name`,
    enabled: true,
    events: [
      {
        id: "before-stream-start",
        trigger: trigger ?? WORKFLOW_TRIGGER_TYPE.CHAT_BEFORE_STREAM_START,
        ...(when !== undefined ? { when } : {}),
        steps: steps ?? [{ type: WORKFLOW_STEP_TYPE.SET_VAR, params: { name: "mode", value: "strict" } }],
      },
    ],
    ...workflowOverrides,
  };
};

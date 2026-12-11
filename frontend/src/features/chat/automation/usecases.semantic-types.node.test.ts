import { describe, expect, it } from "vitest";
import { buildUserId, buildWorkflowId } from "@/test/utils/semantic-type-builders";
import type { UserId } from "@/types/semantic-types.gen";
import { createWorkflow, deleteWorkflow, listWorkflows, setWorkflowEnabled, updateWorkflow } from "./usecases";
import { createWorkflowInput } from "./usecases.test-helpers";
import { assertUserId } from "./usecases.validation";

describe("workflow usecase semantic identifier contracts", () => {
  it("returns a UserId brand from assertUserId", () => {
    const rawUserId = "00000000-0000-4000-8000-000000000003";
    const userId: UserId = assertUserId(rawUserId);

    expect(userId).toBe(rawUserId);
  });

  it("requires UserId brands at workflow usecase entrypoints", () => {
    const rawUserId = "00000000-0000-4000-8000-000000000003";
    const userId = buildUserId();
    const workflowId = buildWorkflowId();
    const input = createWorkflowInput(workflowId);
    const compileOnly = false;

    if (compileOnly) {
      void listWorkflows(userId);
      void createWorkflow(userId, input);
      void updateWorkflow(userId, workflowId, input, "2026-11-13T00:00:00Z");
      void deleteWorkflow(userId, workflowId, "2026-11-13T00:00:00Z");
      void setWorkflowEnabled(userId, workflowId, true, "2026-11-13T00:00:00Z");

      // @ts-expect-error listWorkflows must not accept unparsed wire strings.
      void listWorkflows(rawUserId);
      // @ts-expect-error createWorkflow must not accept unparsed wire strings.
      void createWorkflow(rawUserId, input);
      // @ts-expect-error updateWorkflow must not accept unparsed wire strings.
      void updateWorkflow(rawUserId, workflowId, input, "2026-11-13T00:00:00Z");
      // @ts-expect-error deleteWorkflow must not accept unparsed wire strings.
      void deleteWorkflow(rawUserId, workflowId, "2026-11-13T00:00:00Z");
      // @ts-expect-error setWorkflowEnabled must not accept unparsed wire strings.
      void setWorkflowEnabled(rawUserId, workflowId, true, "2026-11-13T00:00:00Z");
    }

    expect(compileOnly).toBe(false);
  });
});

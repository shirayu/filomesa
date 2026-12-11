import { beforeEach, describe, expect, it, vi } from "vitest";
import { parseWorkflowId } from "@/types/semantic-types.gen";
import { WORKFLOW_USECASE_ERROR_CODE } from "@/types/workflow/contracts.gen";
import type { WorkflowDefinition } from "./types";
import { createWorkflow, listWorkflows, updateWorkflow, WorkflowUseCaseError } from "./usecases";
import { createWorkflowInput, TEST_WORKFLOW_IDS, USER_ID } from "./usecases.test-helpers";

const store = new Map<string, WorkflowDefinition>();
const revision = "2026-11-13T00:00:00Z";

vi.mock("@/types/api", () => ({
  listUserWorkflowsApiWorkflowsGet: vi.fn(async () => ({
    data: {
      workflows: Array.from(store.values()).map((workflow) => ({ workflow, updated_at: revision })),
      invalid_workflows: [],
    },
  })),
  createUserWorkflowApiWorkflowsPost: vi.fn(async ({ body }: { body: { workflow: WorkflowDefinition } }) => {
    const workflow = body.workflow;
    if (store.has(workflow.id)) {
      throw new WorkflowUseCaseError(
        WORKFLOW_USECASE_ERROR_CODE.DUPLICATE_ID,
        `workflow id already exists: ${workflow.id}`,
      );
    }
    store.set(workflow.id, workflow);
    return { data: { workflow, updated_at: revision } };
  }),
  updateUserWorkflowApiWorkflowsWorkflowIdPut: vi.fn(
    async ({
      path,
      body,
    }: {
      path: { workflow_id: string };
      body: { workflow: WorkflowDefinition; expected_updated_at: string };
    }) => {
      if (!store.has(path.workflow_id)) {
        throw new WorkflowUseCaseError(
          WORKFLOW_USECASE_ERROR_CODE.NOT_FOUND,
          `workflow not found: ${path.workflow_id}`,
        );
      }
      store.delete(path.workflow_id);
      store.set(body.workflow.id, body.workflow);
      return { data: { workflow: body.workflow, updated_at: revision } };
    },
  ),
  deleteUserWorkflowApiWorkflowsWorkflowIdDelete: vi.fn(
    async ({ path }: { path: { workflow_id: string }; body: { expected_updated_at: string } }) => {
      if (!store.has(path.workflow_id)) {
        throw new WorkflowUseCaseError(
          WORKFLOW_USECASE_ERROR_CODE.NOT_FOUND,
          `workflow not found: ${path.workflow_id}`,
        );
      }
      store.delete(path.workflow_id);
      return { data: { id: path.workflow_id, deleted: true } };
    },
  ),
  setUserWorkflowEnabledApiWorkflowsWorkflowIdEnabledPatch: vi.fn(
    async ({
      path,
      body,
    }: {
      path: { workflow_id: string };
      body: { enabled: boolean; expected_updated_at: string };
    }) => {
      const workflow = store.get(path.workflow_id);
      if (!workflow) {
        throw new WorkflowUseCaseError(
          WORKFLOW_USECASE_ERROR_CODE.NOT_FOUND,
          `workflow not found: ${path.workflow_id}`,
        );
      }
      const updated = { ...workflow, enabled: body.enabled };
      store.set(path.workflow_id, updated);
      return { data: { workflow: updated, updated_at: revision } };
    },
  ),
}));

describe("automation usecases CRUD", () => {
  beforeEach(() => {
    store.clear();
  });

  it("creates and lists workflows with defaults", async () => {
    const created = await createWorkflow(USER_ID, createWorkflowInput(TEST_WORKFLOW_IDS.DEFAULT));

    expect(created.workflow.execution_priority).toBe(100);
    expect(created.workflow.on_error).toBe("continue");
    expect(created.workflow.events).toHaveLength(1);
    expect(created.workflow.events[0]?.trigger).toBe("trigger.chat.before_stream_start");

    const listed = await listWorkflows(USER_ID);
    expect(listed.workflows).toHaveLength(1);
    expect(listed.workflows[0].id).toBe(TEST_WORKFLOW_IDS.DEFAULT);
    expect(listed.workflowRevisions.get(parseWorkflowId(TEST_WORKFLOW_IDS.DEFAULT))).toBe(revision);
    expect(listed.invalidWorkflows).toEqual([]);
  });

  it("rejects duplicate id on create", async () => {
    await createWorkflow(USER_ID, createWorkflowInput(TEST_WORKFLOW_IDS.DUPLICATE));

    await expect(createWorkflow(USER_ID, createWorkflowInput(TEST_WORKFLOW_IDS.DUPLICATE))).rejects.toThrowError(
      WorkflowUseCaseError,
    );
    await expect(createWorkflow(USER_ID, createWorkflowInput(TEST_WORKFLOW_IDS.DUPLICATE))).rejects.toThrow(
      "workflow id already exists",
    );
  });

  it("updates workflow and keeps list consistent", async () => {
    await createWorkflow(USER_ID, createWorkflowInput(TEST_WORKFLOW_IDS.UPDATE_TARGET));

    const updated = await updateWorkflow(
      USER_ID,
      parseWorkflowId(TEST_WORKFLOW_IDS.UPDATE_TARGET),
      createWorkflowInput(TEST_WORKFLOW_IDS.UPDATE_TARGET, {
        name: "updated-name",
        enabled: false,
        execution_priority: 10,
        on_error: "fail",
      }),
      revision,
    );

    expect(updated.workflow.name).toBe("updated-name");
    expect(updated.workflow.enabled).toBe(false);
    expect(updated.workflow.execution_priority).toBe(10);
    expect(updated.workflow.on_error).toBe("fail");
  });

  it("rejects invalid workflow id format", async () => {
    await expect(createWorkflow(USER_ID, createWorkflowInput("invalid-id-format"))).rejects.toThrow(
      "id must be a UUID v4",
    );
  });

  it("rejects unsupported step type", async () => {
    await expect(
      createWorkflow(
        USER_ID,
        createWorkflowInput(TEST_WORKFLOW_IDS.UNSUPPORTED_STEP, {
          steps: [{ type: "step.unknown.future_step" }],
        }),
      ),
    ).rejects.toThrow("type is unsupported");
  });

  it("rejects invalid when expression", async () => {
    await expect(
      createWorkflow(
        USER_ID,
        createWorkflowInput(TEST_WORKFLOW_IDS.INVALID_WHEN, {
          when: { map: [{ var: "event.values" }] },
        }),
      ),
    ).rejects.toThrow("when expression");
  });

  it("rejects unknown keys in show_interaction payload", async () => {
    await expect(
      createWorkflow(
        USER_ID,
        createWorkflowInput(TEST_WORKFLOW_IDS.INVALID_WHEN, {
          steps: [
            {
              type: "step.ui.show_interaction",
              params: {
                interaction_id: "cta-1",
                interaction_kind: "action",
                component: "button",
                label: "Run",
                payload: { source: "bar" },
              },
            },
          ],
        }),
      ),
    ).rejects.toThrow("payload has unknown key");
  });

  it("accepts confirmation/button with destructive variant", async () => {
    await expect(
      createWorkflow(
        USER_ID,
        createWorkflowInput(TEST_WORKFLOW_IDS.INVALID_WHEN, {
          steps: [
            {
              type: "step.ui.show_interaction",
              params: {
                interaction_id: "confirm-delete",
                interaction_kind: "confirmation",
                component: "button",
                label: "Delete chat",
                variant: "destructive",
                description: "This action cannot be undone.",
                payload: { action: "confirm_delete" },
              },
            },
          ],
        }),
      ),
    ).resolves.toBeDefined();
  });

  it("rejects unsupported interaction_kind/component pair", async () => {
    await expect(
      createWorkflow(
        USER_ID,
        createWorkflowInput(TEST_WORKFLOW_IDS.INVALID_WHEN, {
          steps: [
            {
              type: "step.ui.show_interaction",
              params: {
                interaction_id: "x",
                interaction_kind: "confirmation",
                component: "notice",
                label: "Hello",
              },
            },
          ],
        }),
      ),
    ).rejects.toThrow("unsupported interaction_kind/component pair");
  });

  it("rejects unsupported variant value", async () => {
    await expect(
      createWorkflow(
        USER_ID,
        createWorkflowInput(TEST_WORKFLOW_IDS.INVALID_WHEN, {
          steps: [
            {
              type: "step.ui.show_interaction",
              params: {
                interaction_id: "x",
                interaction_kind: "action",
                component: "button",
                label: "Click",
                variant: "outline",
              },
            },
          ],
        }),
      ),
    ).rejects.toThrow("unsupported value");
  });

  it("accepts selection/button_group with valid options", async () => {
    await expect(
      createWorkflow(
        USER_ID,
        createWorkflowInput(TEST_WORKFLOW_IDS.INVALID_WHEN, {
          steps: [
            {
              type: "step.ui.show_interaction",
              params: {
                interaction_id: "lang-picker",
                interaction_kind: "selection",
                component: "button_group",
                label: "Choose language",
                options: [
                  { label: "Japanese", value: "ja" },
                  { label: "English", value: "en" },
                ],
              },
            },
          ],
        }),
      ),
    ).resolves.toBeDefined();
  });

  it("accepts selection/button_group with options_from", async () => {
    await expect(
      createWorkflow(
        USER_ID,
        createWorkflowInput(TEST_WORKFLOW_IDS.INVALID_WHEN, {
          steps: [
            {
              type: "step.ui.show_interaction",
              params: {
                interaction_id: "reply-suggestions",
                interaction_kind: "selection",
                component: "button_group",
                label: "Reply suggestions",
                options_from: { var: "vars.suggestions" },
              },
            },
          ],
        }),
      ),
    ).resolves.toBeDefined();
  });

  it("accepts clear_on_action=false for selection/button_group", async () => {
    await expect(
      createWorkflow(
        USER_ID,
        createWorkflowInput(TEST_WORKFLOW_IDS.INVALID_WHEN, {
          steps: [
            {
              type: "step.ui.show_interaction",
              params: {
                interaction_id: "reply-suggestions",
                interaction_kind: "selection",
                component: "button_group",
                label: "Reply suggestions",
                clear_on_action: false,
                options: [{ label: "Tell me more", value: "Tell me more" }],
              },
            },
          ],
        }),
      ),
    ).resolves.toBeDefined();
  });

  it("rejects non-boolean clear_on_action", async () => {
    await expect(
      createWorkflow(
        USER_ID,
        createWorkflowInput(TEST_WORKFLOW_IDS.INVALID_WHEN, {
          steps: [
            {
              type: "step.ui.show_interaction",
              params: {
                interaction_id: "reply-suggestions",
                interaction_kind: "selection",
                component: "button_group",
                label: "Reply suggestions",
                clear_on_action: "false",
                options: [{ label: "Tell me more", value: "Tell me more" }],
              },
            },
          ],
        }),
      ),
    ).rejects.toThrow("clear_on_action must be a boolean");
  });

  it("accepts input/text_input", async () => {
    await expect(
      createWorkflow(
        USER_ID,
        createWorkflowInput(TEST_WORKFLOW_IDS.INVALID_WHEN, {
          steps: [
            {
              type: "step.ui.show_interaction",
              params: {
                interaction_id: "persona-input",
                interaction_kind: "input",
                component: "text_input",
                label: "Enter persona name",
                placeholder: "e.g. Socrates",
              },
            },
          ],
        }),
      ),
    ).resolves.toBeDefined();
  });

  it("rejects selection missing options", async () => {
    await expect(
      createWorkflow(
        USER_ID,
        createWorkflowInput(TEST_WORKFLOW_IDS.INVALID_WHEN, {
          steps: [
            {
              type: "step.ui.show_interaction",
              params: {
                interaction_id: "x",
                interaction_kind: "selection",
                component: "button_group",
                label: "Pick one",
              },
            },
          ],
        }),
      ),
    ).rejects.toThrow("options or options_from");
  });

  it("rejects selection with both options and options_from", async () => {
    await expect(
      createWorkflow(
        USER_ID,
        createWorkflowInput(TEST_WORKFLOW_IDS.INVALID_WHEN, {
          steps: [
            {
              type: "step.ui.show_interaction",
              params: {
                interaction_id: "x",
                interaction_kind: "selection",
                component: "button_group",
                label: "Pick one",
                options: [{ label: "A", value: "a" }],
                options_from: { var: "vars.options" },
              },
            },
          ],
        }),
      ),
    ).rejects.toThrow("only one of options or options_from");
  });

  it("rejects selection with invalid options items", async () => {
    await expect(
      createWorkflow(
        USER_ID,
        createWorkflowInput(TEST_WORKFLOW_IDS.INVALID_WHEN, {
          steps: [
            {
              type: "step.ui.show_interaction",
              params: {
                interaction_id: "x",
                interaction_kind: "selection",
                component: "button_group",
                label: "Pick one",
                options: [{ label: "Only label" }],
              },
            },
          ],
        }),
      ),
    ).rejects.toThrow("string 'label' and 'value'");
  });

  it("rejects selection with payload", async () => {
    await expect(
      createWorkflow(
        USER_ID,
        createWorkflowInput(TEST_WORKFLOW_IDS.INVALID_WHEN, {
          steps: [
            {
              type: "step.ui.show_interaction",
              params: {
                interaction_id: "x",
                interaction_kind: "selection",
                component: "button_group",
                label: "Pick one",
                options: [{ label: "A", value: "a" }],
                payload: { action: "do_something" },
              },
            },
          ],
        }),
      ),
    ).rejects.toThrow("payload is not allowed");
  });

  it("rejects input with payload", async () => {
    await expect(
      createWorkflow(
        USER_ID,
        createWorkflowInput(TEST_WORKFLOW_IDS.INVALID_WHEN, {
          steps: [
            {
              type: "step.ui.show_interaction",
              params: {
                interaction_id: "x",
                interaction_kind: "input",
                component: "text_input",
                label: "Enter text",
                payload: { action: "do_something" },
              },
            },
          ],
        }),
      ),
    ).rejects.toThrow("payload is not allowed");
  });
});

import { describe, expect, it } from "vitest";
import { buildMessageId, buildSessionId, buildWorkflowId } from "@/test/utils/semantic-type-builders";
import { trustedWorkflowInteractionId } from "@/types/semantic-types.gen";
import { applySessionOpenedAutomation, applyWorkflowUiActionAutomation, WorkflowFailError } from "./runtime";
import type { SessionOpenedTriggerEvent, WorkflowDefinition, WorkflowUiActionTriggerEvent } from "./types";

describe("ui interaction automation", () => {
  it("collects interactions for session_opened workflows", async () => {
    const event: SessionOpenedTriggerEvent = {
      trigger: "trigger.chat.session_opened",
      event: {
        chat: {
          session_id: null,
          is_temp_session: true,
          open_reason: "new_temp_chat",
        },
      },
    };
    const workflows: WorkflowDefinition[] = [
      {
        schema_version: 4,
        id: buildWorkflowId("workflow.session.opened"),
        name: "session opened workflow",
        enabled: true,
        execution_priority: 100,
        on_error: "fail",
        events: [
          {
            id: "e1",
            trigger: "trigger.chat.session_opened",
            when: true,
            steps: [
              {
                type: "step.ui.show_interaction",
                params: {
                  interaction_id: "welcome",
                  interaction_kind: "display",
                  component: "notice",
                  label: "Welcome",
                  description: "Hello",
                },
              },
            ],
          },
        ],
      },
    ];

    const result = await applySessionOpenedAutomation({ event, workflows });

    expect(result.selectedWorkflowIds).toEqual([buildWorkflowId("workflow.session.opened")]);
    expect(result.interactions).toEqual([
      {
        workflow_id: buildWorkflowId("workflow.session.opened"),
        interactions: [
          {
            interaction_id: "welcome",
            interaction_kind: "display",
            component: "notice",
            label: "Welcome",
            description: "Hello",
            disabled: false,
            payload: null,
            display: null,
          },
        ],
      },
    ]);
  });

  it("returns the target workflow next interaction state for workflow_ui_action", async () => {
    const event: WorkflowUiActionTriggerEvent = {
      trigger: "trigger.chat.workflow_ui_action",
      event: {
        interaction: {
          workflow_id: buildWorkflowId("workflow.action"),
          interaction_id: trustedWorkflowInteractionId("cta-1"),
          interaction_kind: "action",
          component: "button",
          event_kind: "action_clicked",
          value: null,
          values: null,
          payload: null,
        },
        chat: {
          session_id: buildSessionId(),
          message_id: buildMessageId(),
        },
        request: { messages: [] },
      },
    };
    const workflows: WorkflowDefinition[] = [
      {
        schema_version: 4,
        id: buildWorkflowId("workflow.action"),
        name: "action workflow",
        enabled: true,
        execution_priority: 100,
        on_error: "fail",
        events: [
          {
            id: "handle-action",
            trigger: "trigger.chat.workflow_ui_action",
            when: { "==": [{ var: "event.interaction.workflow_id" }, buildWorkflowId("workflow.action")] },
            steps: [
              {
                type: "step.ui.show_interaction",
                params: {
                  interaction_id: "done",
                  interaction_kind: "display",
                  component: "notice",
                  label: "Done",
                },
              },
            ],
          },
        ],
      },
      {
        schema_version: 4,
        id: buildWorkflowId("workflow.other"),
        name: "other workflow",
        enabled: true,
        execution_priority: 101,
        on_error: "fail",
        events: [
          {
            id: "handle-other",
            trigger: "trigger.chat.workflow_ui_action",
            when: { "==": [{ var: "event.interaction.workflow_id" }, buildWorkflowId("workflow.other")] },
            steps: [
              {
                type: "step.ui.show_interaction",
                params: {
                  interaction_id: "ignored",
                  interaction_kind: "display",
                  component: "notice",
                  label: "Ignored",
                },
              },
            ],
          },
        ],
      },
    ];

    const result = await applyWorkflowUiActionAutomation({ event, workflows });

    expect(result.selectedWorkflowIds).toEqual([buildWorkflowId("workflow.action")]);
    expect(result.targetWorkflowId).toBe(buildWorkflowId("workflow.action"));
    expect(result.interactions).toEqual([
      {
        interaction_id: "done",
        interaction_kind: "display",
        component: "notice",
        label: "Done",
        disabled: false,
        payload: null,
        display: null,
      },
    ]);
  });

  it("evaluates workflow_ui_action event fields in when and templates", async () => {
    const messageId = buildMessageId("00000000-0000-4000-8000-000000000009");
    const event: WorkflowUiActionTriggerEvent = {
      trigger: "trigger.chat.workflow_ui_action",
      event: {
        interaction: {
          workflow_id: buildWorkflowId("workflow.action"),
          interaction_id: trustedWorkflowInteractionId("cta-1"),
          interaction_kind: "action",
          component: "button",
          event_kind: "action_clicked",
          value: "run",
          values: null,
          payload: { action: "rewrite_as_checklist" },
        },
        chat: {
          session_id: buildSessionId(),
          message_id: messageId,
        },
        request: { messages: [] },
      },
    };
    const workflows: WorkflowDefinition[] = [
      {
        schema_version: 4,
        id: buildWorkflowId("workflow.action"),
        name: "action workflow",
        enabled: true,
        execution_priority: 100,
        on_error: "fail",
        events: [
          {
            id: "handle-rewrite",
            trigger: "trigger.chat.workflow_ui_action",
            when: {
              and: [
                { "==": [{ var: "event.interaction.workflow_id" }, buildWorkflowId("workflow.action")] },
                { "==": [{ var: "event.interaction.event_kind" }, "action_clicked"] },
                { "==": [{ var: "event.interaction.payload.action" }, "rewrite_as_checklist"] },
              ],
            },
            steps: [
              {
                type: "step.ui.show_interaction",
                params: {
                  interaction_id: "result",
                  interaction_kind: "display",
                  component: "notice",
                  label: "Handled {{event.interaction.interaction_id}}",
                  description: "message={{event.chat.message_id}} value={{event.interaction.value}}",
                },
              },
            ],
          },
          {
            id: "handle-dismissed",
            trigger: "trigger.chat.workflow_ui_action",
            when: {
              "==": [{ var: "event.interaction.event_kind" }, "dismissed"],
            },
            steps: [
              {
                type: "step.ui.show_interaction",
                params: {
                  interaction_id: "ignored",
                  interaction_kind: "display",
                  component: "notice",
                  label: "Ignored",
                },
              },
            ],
          },
        ],
      },
    ];

    const result = await applyWorkflowUiActionAutomation({ event, workflows });

    expect(result.selectedWorkflowIds).toEqual([buildWorkflowId("workflow.action")]);
    expect(result.interactions).toEqual([
      {
        interaction_id: "result",
        interaction_kind: "display",
        component: "notice",
        label: "Handled cta-1",
        description: `message=${messageId} value=run`,
        disabled: false,
        payload: null,
        display: null,
        title: undefined,
        variant: undefined,
      },
    ]);
  });

  it("clears target workflow interactions when workflow_ui_action has no matching handler", async () => {
    const event: WorkflowUiActionTriggerEvent = {
      trigger: "trigger.chat.workflow_ui_action",
      event: {
        interaction: {
          workflow_id: buildWorkflowId("workflow.action"),
          interaction_id: trustedWorkflowInteractionId("cta-1"),
          interaction_kind: "action",
          component: "button",
          event_kind: "action_clicked",
          value: null,
          values: null,
          payload: { action: "unknown" },
        },
        chat: {
          session_id: buildSessionId(),
          message_id: buildMessageId(),
        },
        request: { messages: [] },
      },
    };
    const workflows: WorkflowDefinition[] = [
      {
        schema_version: 4,
        id: buildWorkflowId("workflow.action"),
        name: "action workflow",
        enabled: true,
        execution_priority: 100,
        on_error: "fail",
        events: [
          {
            id: "handle-known",
            trigger: "trigger.chat.workflow_ui_action",
            when: { "==": [{ var: "event.interaction.payload.action" }, "known"] },
            steps: [
              {
                type: "step.ui.show_interaction",
                params: {
                  interaction_id: "ignored",
                  interaction_kind: "display",
                  component: "notice",
                  label: "Ignored",
                },
              },
            ],
          },
        ],
      },
    ];

    const result = await applyWorkflowUiActionAutomation({ event, workflows });

    expect(result.selectedWorkflowIds).toEqual([]);
    expect(result.targetWorkflowId).toBe(buildWorkflowId("workflow.action"));
    expect(result.interactions).toEqual([]);
  });

  it("ignores disabled workflow_ui_action events", async () => {
    const event: WorkflowUiActionTriggerEvent = {
      trigger: "trigger.chat.workflow_ui_action",
      event: {
        interaction: {
          workflow_id: buildWorkflowId("workflow.action"),
          interaction_id: trustedWorkflowInteractionId("cta-1"),
          interaction_kind: "action",
          component: "button",
          event_kind: "action_clicked",
          value: null,
          values: null,
          payload: { action: "run" },
        },
        chat: {
          session_id: buildSessionId(),
          message_id: buildMessageId(),
        },
        request: { messages: [] },
      },
    };
    const workflows: WorkflowDefinition[] = [
      {
        schema_version: 4,
        id: buildWorkflowId("workflow.action"),
        name: "action workflow",
        enabled: true,
        execution_priority: 100,
        on_error: "fail",
        events: [
          {
            id: "handle-run",
            trigger: "trigger.chat.workflow_ui_action",
            enabled: false,
            when: { "==": [{ var: "event.interaction.payload.action" }, "run"] },
            steps: [
              {
                type: "step.ui.show_interaction",
                params: {
                  interaction_id: "ignored",
                  interaction_kind: "display",
                  component: "notice",
                  label: "Ignored",
                },
              },
            ],
          },
        ],
      },
    ];

    const result = await applyWorkflowUiActionAutomation({ event, workflows });

    expect(result.selectedWorkflowIds).toEqual([]);
    expect(result.targetWorkflowId).toBe(buildWorkflowId("workflow.action"));
    expect(result.interactions).toEqual([]);
  });

  it("fails ambiguous workflow_ui_action handlers in the owner workflow", async () => {
    const event: WorkflowUiActionTriggerEvent = {
      trigger: "trigger.chat.workflow_ui_action",
      event: {
        interaction: {
          workflow_id: buildWorkflowId("workflow.action"),
          interaction_id: trustedWorkflowInteractionId("cta-1"),
          interaction_kind: "action",
          component: "button",
          event_kind: "action_clicked",
          value: null,
          values: null,
          payload: { action: "run" },
        },
        chat: {
          session_id: buildSessionId(),
          message_id: buildMessageId(),
        },
        request: { messages: [] },
      },
    };
    const workflows: WorkflowDefinition[] = [
      {
        schema_version: 4,
        id: buildWorkflowId("workflow.action"),
        name: "action workflow",
        enabled: true,
        execution_priority: 100,
        on_error: "fail",
        events: [
          {
            id: "handle-a",
            trigger: "trigger.chat.workflow_ui_action",
            when: true,
            steps: [{ type: "step.set.var", params: { name: "handled", value: "a" } }],
          },
          {
            id: "handle-b",
            trigger: "trigger.chat.workflow_ui_action",
            when: true,
            steps: [{ type: "step.set.var", params: { name: "handled", value: "b" } }],
          },
        ],
      },
    ];

    await expect(applyWorkflowUiActionAutomation({ event, workflows })).rejects.toBeInstanceOf(WorkflowFailError);
  });
});

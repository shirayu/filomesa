import { describe, expect, it } from "vitest";
import { WHEN_FIELD_SPECS_BY_TRIGGER, WORKFLOW_TRIGGER_TYPE } from "@/types/workflow/contracts.gen";
import { resolveWhenFields } from "./WorkflowQueryBuilderControls";

describe("resolveWhenFields", () => {
  it("exposes event.stream fields for stream_chunk_received", () => {
    const fields = resolveWhenFields(WORKFLOW_TRIGGER_TYPE.CHAT_STREAM_CHUNK_RECEIVED);
    const fieldNames = fields.map((field) => field.name);

    expect(fieldNames).toContain("event.stream.sequence");
    expect(fieldNames).toContain("event.stream.content");
    expect(fieldNames).toContain("event.chat.selected_model");
  });

  it("does not expose event.stream fields for before_stream_start", () => {
    const fields = resolveWhenFields(WORKFLOW_TRIGGER_TYPE.CHAT_BEFORE_STREAM_START);
    const fieldNames = fields.map((field) => field.name);

    expect(fieldNames).not.toContain("event.stream.sequence");
    expect(fieldNames).not.toContain("event.stream.status");
    expect(fieldNames).toContain("event.chat.selected_model");
  });

  it("includes final-status field for stream_finished", () => {
    const fields = resolveWhenFields(WORKFLOW_TRIGGER_TYPE.CHAT_STREAM_FINISHED);

    expect(fields.map((field) => field.name)).toContain("event.stream.status");
  });

  it("exposes workflow_ui_action event_kind as an enum-backed field", () => {
    const fields = resolveWhenFields(WORKFLOW_TRIGGER_TYPE.CHAT_WORKFLOW_UI_ACTION);
    const eventKindField = WHEN_FIELD_SPECS_BY_TRIGGER[WORKFLOW_TRIGGER_TYPE.CHAT_WORKFLOW_UI_ACTION].find(
      (field) => field.path === "event.interaction.event_kind",
    );

    expect(fields.map((field) => field.name)).toContain("event.interaction.event_kind");
    expect(eventKindField?.enum_values).toEqual(["action_clicked"]);
  });
});

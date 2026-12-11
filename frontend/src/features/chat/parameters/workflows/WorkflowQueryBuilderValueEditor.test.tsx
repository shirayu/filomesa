import { fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type React from "react";
import { describe, expect, it, vi } from "vitest";
import { WHEN_FIELD_VALUE_TYPE } from "@/types/workflow/contracts.gen";
import { createRqbValueEditor, type WhenFieldSpec } from "./WorkflowQueryBuilderValueEditor";

const EVENT_KIND_FIELD_SPEC: WhenFieldSpec = {
  path: "event.interaction.event_kind",
  value_type: WHEN_FIELD_VALUE_TYPE.STRING,
  enum_values: ["action_clicked"],
};

const renderValueEditor = (
  specs: WhenFieldSpec[],
  overrides: Partial<React.ComponentProps<ReturnType<typeof createRqbValueEditor>>> = {},
) => {
  const handleOnChange = vi.fn();
  const ValueEditor = createRqbValueEditor(specs);
  const field = specs[0]?.path ?? "event.chat.selected_model";

  render(
    <ValueEditor
      field={field}
      value=""
      handleOnChange={handleOnChange}
      operator="="
      valueSource="value"
      disabled={false}
      path={[0]}
      level={0}
      rule={{ field, operator: "=", value: "" }}
      fieldData={{
        name: field,
        label: field,
        value: field,
      }}
      schema={undefined!}
      {...overrides}
    />,
  );

  return handleOnChange;
};

describe("WorkflowQueryBuilderValueEditor", () => {
  it("renders enum-backed string fields with a select trigger", () => {
    const handleOnChange = vi.fn();
    const ValueEditor = createRqbValueEditor([EVENT_KIND_FIELD_SPEC]);

    render(
      <ValueEditor
        field={EVENT_KIND_FIELD_SPEC.path}
        value="action_clicked"
        handleOnChange={handleOnChange}
        operator="="
        valueSource="value"
        disabled={false}
        path={[0]}
        level={0}
        rule={{ field: EVENT_KIND_FIELD_SPEC.path, operator: "=", value: "action_clicked" }}
        fieldData={{
          name: EVENT_KIND_FIELD_SPEC.path,
          label: EVENT_KIND_FIELD_SPEC.path,
          value: EVENT_KIND_FIELD_SPEC.path,
        }}
        schema={undefined!}
      />,
    );

    expect(screen.getByRole("combobox")).toBeInTheDocument();
    expect(screen.queryByRole("textbox")).not.toBeInTheDocument();
  });

  it("keeps plain string fields on text input", () => {
    const handleOnChange = vi.fn();
    const ValueEditor = createRqbValueEditor([
      { path: "event.chat.selected_model", value_type: WHEN_FIELD_VALUE_TYPE.STRING },
    ]);

    render(
      <ValueEditor
        field="event.chat.selected_model"
        value="gpt-5.4"
        handleOnChange={handleOnChange}
        operator="="
        valueSource="value"
        disabled={false}
        path={[0]}
        level={0}
        rule={{ field: "event.chat.selected_model", operator: "=", value: "gpt-5.4" }}
        fieldData={{
          name: "event.chat.selected_model",
          label: "event.chat.selected_model",
          value: "event.chat.selected_model",
        }}
        schema={undefined!}
      />,
    );

    const input = screen.getByRole("textbox");
    fireEvent.change(input, { target: { value: "gpt-5.5" } });

    expect(input).toBeInTheDocument();
    expect(handleOnChange).toHaveBeenCalledWith("gpt-5.5");
  });

  it("falls back to a text editor for non-string field values", () => {
    const handleOnChange = renderValueEditor([], { field: "event.unknown", value: "initial" });

    fireEvent.change(screen.getByRole("textbox"), { target: { value: "updated" } });

    expect(handleOnChange).toHaveBeenCalledWith("updated");
  });

  it("renders custom enum values so existing rules remain selectable", async () => {
    const user = userEvent.setup();
    const handleOnChange = renderValueEditor([EVENT_KIND_FIELD_SPEC], { value: "custom_event" });

    await user.click(screen.getByRole("combobox"));
    expect(screen.getByRole("option", { name: "custom_event" })).toBeInTheDocument();
    await user.click(screen.getByRole("option", { name: "action_clicked" }));

    expect(handleOnChange).toHaveBeenCalledWith("action_clicked");
  });

  it("normalizes boolean fields through a select", async () => {
    const user = userEvent.setup();
    const handleOnChange = renderValueEditor([
      { path: "event.chat.is_streaming", value_type: WHEN_FIELD_VALUE_TYPE.BOOLEAN },
    ]);

    await user.click(screen.getByRole("combobox"));
    await user.click(screen.getByRole("option", { name: "true" }));

    expect(handleOnChange).toHaveBeenCalledWith(true);
  });

  it("normalizes number input and allows clearing it", () => {
    const handleOnChange = renderValueEditor(
      [{ path: "event.chat.message_count", value_type: WHEN_FIELD_VALUE_TYPE.NUMBER }],
      { value: 2 },
    );
    const input = screen.getByRole("spinbutton");

    fireEvent.change(input, { target: { value: "3" } });
    fireEvent.change(input, { target: { value: "" } });

    expect(handleOnChange).toHaveBeenCalledWith(3);
    expect(handleOnChange).toHaveBeenCalledWith("");
  });

  it("renders structured object and array values as JSON text", () => {
    const objectChange = renderValueEditor([{ path: "event.metadata", value_type: WHEN_FIELD_VALUE_TYPE.OBJECT }], {
      value: { ok: true },
    });
    expect(screen.getByRole("textbox")).toHaveValue('{"ok":true}');
    fireEvent.change(screen.getByRole("textbox"), { target: { value: '{"next":1}' } });
    expect(objectChange).toHaveBeenCalledWith('{"next":1}');
  });

  it("uses array fallback for array fields without an object value", () => {
    renderValueEditor([{ path: "event.items", value_type: WHEN_FIELD_VALUE_TYPE.ARRAY }], { value: undefined });

    expect(screen.getByRole("textbox")).toHaveValue("[]");
  });

  it("switches nullable fields from null to typed defaults", async () => {
    const user = userEvent.setup();
    const handleOnChange = renderValueEditor(
      [{ path: "event.maybe_count", value_type: WHEN_FIELD_VALUE_TYPE.NUMBER_OR_NULL }],
      { value: null },
    );

    await user.click(screen.getByRole("combobox"));
    await user.click(screen.getByRole("option", { name: "value" }));
    expect(handleOnChange).toHaveBeenCalledWith(0);
  });

  it("switches nullable fields from a value to null", async () => {
    const user = userEvent.setup();
    const handleOnChange = renderValueEditor(
      [{ path: "event.maybe_count", value_type: WHEN_FIELD_VALUE_TYPE.NUMBER_OR_NULL }],
      { value: 4 },
    );

    await user.click(screen.getByRole("combobox"));
    await user.click(screen.getByRole("option", { name: "null" }));
    expect(handleOnChange).toHaveBeenCalledWith(null);
  });

  it("resolves STRING_OR_NULL base type and uses empty string default when no enums", async () => {
    const user = userEvent.setup();
    const handleOnChange = renderValueEditor(
      [{ path: "event.maybe_str", value_type: WHEN_FIELD_VALUE_TYPE.STRING_OR_NULL }],
      { value: null },
    );

    await user.click(screen.getByRole("combobox"));
    await user.click(screen.getByRole("option", { name: "value" }));

    expect(handleOnChange).toHaveBeenCalledWith("");
  });

  it("resolves BOOLEAN_OR_NULL base type and uses false as default", async () => {
    const user = userEvent.setup();
    const handleOnChange = renderValueEditor(
      [{ path: "event.maybe_bool", value_type: WHEN_FIELD_VALUE_TYPE.BOOLEAN_OR_NULL }],
      { value: null },
    );

    await user.click(screen.getAllByRole("combobox")[0]);
    await user.click(screen.getByRole("option", { name: "value" }));

    expect(handleOnChange).toHaveBeenCalledWith(false);
  });

  it("resolves OBJECT_OR_NULL base type and uses empty object as default", async () => {
    const user = userEvent.setup();
    const handleOnChange = renderValueEditor(
      [{ path: "event.maybe_obj", value_type: WHEN_FIELD_VALUE_TYPE.OBJECT_OR_NULL }],
      { value: null },
    );

    await user.click(screen.getByRole("combobox"));
    await user.click(screen.getByRole("option", { name: "value" }));

    expect(handleOnChange).toHaveBeenCalledWith({});
  });

  it("resolves ARRAY_OR_NULL base type and uses empty array as default", async () => {
    const user = userEvent.setup();
    const handleOnChange = renderValueEditor(
      [{ path: "event.maybe_arr", value_type: WHEN_FIELD_VALUE_TYPE.ARRAY_OR_NULL }],
      { value: null },
    );

    await user.click(screen.getByRole("combobox"));
    await user.click(screen.getByRole("option", { name: "value" }));

    expect(handleOnChange).toHaveBeenCalledWith([]);
  });

  it("does not call onChange when switching from value to value on a nullable field", async () => {
    const user = userEvent.setup();
    const handleOnChange = renderValueEditor(
      [{ path: "event.maybe_count", value_type: WHEN_FIELD_VALUE_TYPE.NUMBER_OR_NULL }],
      { value: 4 },
    );

    // open null/value picker and click value again (already value → no-op)
    await user.click(screen.getAllByRole("combobox")[0]);
    await user.click(screen.getByRole("option", { name: "value" }));

    expect(handleOnChange).not.toHaveBeenCalled();
  });

  it("uses enum first value as nullable default", async () => {
    const user = userEvent.setup();
    const handleOnChange = renderValueEditor(
      [{ path: "event.kind", value_type: WHEN_FIELD_VALUE_TYPE.STRING_OR_NULL, enum_values: ["first", "second"] }],
      { value: null },
    );

    await user.click(screen.getByRole("combobox"));
    await user.click(screen.getByRole("option", { name: "value" }));

    expect(handleOnChange).toHaveBeenCalledWith("first");
  });
});

import { fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { createInvalidPayload } from "@/test/utils/raw-boundary";
import { WORKFLOW_STEP_TYPE } from "@/types/workflow/contracts.gen";
import { ExtractJsonPathForm } from "../ExtractJsonPathForm";
import { GuardCooldownForm } from "../GuardCooldownForm";
import { NotifyUserForm } from "../NotifyUserForm";
import { ShowInteractionForm } from "../ShowInteractionForm";
import { OptionsEditor, parseOptions } from "../ShowInteractionOptionsEditor";
import { StepParamsEditor } from "../StepParamsEditor";

vi.mock("react-i18next", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-i18next")>()),
  useTranslation: () => ({
    t: (key: string, params?: Record<string, unknown>) => (params ? `${key}:${JSON.stringify(params)}` : key),
  }),
}));

vi.mock("@/hooks/resources/useModels", () => ({
  useModels: () => ({
    availableModels: [],
    isLoadingModels: false,
    runningModels: new Set(),
  }),
}));

vi.mock("@/hooks/useModelPreferences", () => ({
  useModelPreferences: () => ({
    getModelPreference: () => null,
  }),
}));

const lastJson = (mock: ReturnType<typeof vi.fn>): Record<string, unknown> =>
  createInvalidPayload<Record<string, unknown>>(JSON.parse(String(mock.mock.calls.at(-1)?.[0] ?? "{}")));

describe("ExtractJsonPathForm", () => {
  it("renders empty fields from empty paramsJson", () => {
    render(<ExtractJsonPathForm paramsJson="{}" onChange={vi.fn()} />);
    expect(screen.getByText("chat.parameters.workflows.dialog.extractJsonPathInput")).toBeInTheDocument();
    expect(screen.getByText("chat.parameters.workflows.dialog.extractJsonPathPath")).toBeInTheDocument();
  });

  it("renders existing path value", () => {
    render(<ExtractJsonPathForm paramsJson='{"path":"$.result"}' onChange={vi.fn()} />);
    const textboxes = screen.getAllByRole("textbox");
    if (!(textboxes[1] instanceof HTMLInputElement)) throw new Error("path input not found");
    expect(textboxes[1].value).toBe("$.result");
  });

  it("renders existing input value as JSON", () => {
    render(<ExtractJsonPathForm paramsJson='{"input":{"key":"val"},"path":"$.key"}' onChange={vi.fn()} />);
    const textareas = screen.getAllByRole("textbox");
    expect(textareas[0].tagName).toBe("TEXTAREA");
    if (!(textareas[0] instanceof HTMLTextAreaElement)) throw new Error("input textarea not found");
    expect(textareas[0].value).toContain('"key"');
  });

  it("serializes path change", () => {
    const onChange = vi.fn();
    render(<ExtractJsonPathForm paramsJson='{"path":"$.old"}' onChange={onChange} />);
    const textboxes = screen.getAllByRole("textbox");
    fireEvent.change(textboxes[1], { target: { value: "$.new" } });
    expect(lastJson(onChange)).toEqual({ path: "$.new" });
  });

  it("omits path when cleared", () => {
    const onChange = vi.fn();
    render(<ExtractJsonPathForm paramsJson='{"path":"$.result"}' onChange={onChange} />);
    const textboxes = screen.getAllByRole("textbox");
    fireEvent.change(textboxes[1], { target: { value: "" } });
    expect(onChange).toHaveBeenLastCalledWith("");
  });

  it("serializes valid JSON input", () => {
    const onChange = vi.fn();
    render(<ExtractJsonPathForm paramsJson='{"path":"$.x"}' onChange={onChange} />);
    const textboxes = screen.getAllByRole("textbox");
    fireEvent.change(textboxes[0], { target: { value: '{"a":1}' } });
    expect(lastJson(onChange)).toEqual({ input: { a: 1 }, path: "$.x" });
  });

  it("stores raw string when input JSON is invalid", () => {
    const onChange = vi.fn();
    render(<ExtractJsonPathForm paramsJson='{"path":"$.x"}' onChange={onChange} />);
    const textboxes = screen.getAllByRole("textbox");
    fireEvent.change(textboxes[0], { target: { value: "not-json" } });
    expect(lastJson(onChange)).toEqual({ input: "not-json", path: "$.x" });
  });

  it("calls onChange with empty string when both fields are cleared", () => {
    const onChange = vi.fn();
    render(<ExtractJsonPathForm paramsJson='{"path":"$.x"}' onChange={onChange} />);
    const textboxes = screen.getAllByRole("textbox");
    fireEvent.change(textboxes[1], { target: { value: "" } });
    expect(onChange).toHaveBeenLastCalledWith("");
  });

  it("shows via StepParamsEditor for EXTRACT_JSON_PATH type", () => {
    render(<StepParamsEditor type={WORKFLOW_STEP_TYPE.EXTRACT_JSON_PATH} paramsJson="{}" onChange={vi.fn()} />);
    expect(screen.getByText("chat.parameters.workflows.dialog.extractJsonPathInput")).toBeInTheDocument();
  });
});

describe("OptionsEditor (ShowInteractionOptionsEditor)", () => {
  it("renders existing options", () => {
    const options = [{ id: "opt-0", label: "Option A", value: "a" }];
    render(<OptionsEditor options={options} onChangeOptions={vi.fn()} />);
    expect(screen.getByDisplayValue("Option A")).toBeInTheDocument();
    expect(screen.getByDisplayValue("a")).toBeInTheDocument();
  });

  it("adds a new empty option when clicking add button", async () => {
    const user = userEvent.setup();
    const onChangeOptions = vi.fn();
    render(<OptionsEditor options={[]} onChangeOptions={onChangeOptions} />);
    await user.click(
      screen.getByRole("button", { name: "chat.parameters.workflows.dialog.showInteractionOptionsAddOption" }),
    );
    expect(onChangeOptions).toHaveBeenCalledWith([expect.objectContaining({ label: "", value: "" })]);
  });

  it("updates label when label input changes", () => {
    const options = [{ id: "opt-1", label: "Old", value: "v" }];
    const onChangeOptions = vi.fn();
    render(<OptionsEditor options={options} onChangeOptions={onChangeOptions} />);
    const inputs = screen.getAllByRole("textbox");
    fireEvent.change(inputs[0], { target: { value: "New" } });
    expect(onChangeOptions).toHaveBeenCalledWith([expect.objectContaining({ label: "New", value: "v" })]);
  });

  it("updates value when value input changes", () => {
    const options = [{ id: "opt-2", label: "L", value: "old" }];
    const onChangeOptions = vi.fn();
    render(<OptionsEditor options={options} onChangeOptions={onChangeOptions} />);
    const inputs = screen.getAllByRole("textbox");
    fireEvent.change(inputs[1], { target: { value: "new" } });
    expect(onChangeOptions).toHaveBeenCalledWith([expect.objectContaining({ label: "L", value: "new" })]);
  });

  it("removes option when delete button is clicked", async () => {
    const user = userEvent.setup();
    const options = [
      { id: "opt-3", label: "A", value: "a" },
      { id: "opt-4", label: "B", value: "b" },
    ];
    const onChangeOptions = vi.fn();
    render(<OptionsEditor options={options} onChangeOptions={onChangeOptions} />);
    const deleteButtons = screen.getAllByRole("button", { name: "x" });
    await user.click(deleteButtons[0]);
    expect(onChangeOptions).toHaveBeenCalledWith([expect.objectContaining({ label: "B", value: "b" })]);
  });

  it("renders add button even with empty options", () => {
    render(<OptionsEditor options={[]} onChangeOptions={vi.fn()} />);
    expect(screen.getByRole("button")).toBeInTheDocument();
  });
});

describe("parseOptions", () => {
  it("returns empty array for non-array input", () => {
    expect(parseOptions(null)).toEqual([]);
    expect(parseOptions({})).toEqual([]);
    expect(parseOptions("string")).toEqual([]);
  });

  it("parses valid option objects", () => {
    const result = parseOptions([
      { label: "Yes", value: "yes" },
      { label: "No", value: "no" },
    ]);
    expect(result).toHaveLength(2);
    expect(result[0]).toMatchObject({ label: "Yes", value: "yes" });
    expect(result[1]).toMatchObject({ label: "No", value: "no" });
  });

  it("skips items missing label or value strings", () => {
    const result = parseOptions([
      { label: "Valid", value: "v" },
      { label: 123, value: "v" },
      { label: "L" },
      null,
      "string",
    ]);
    expect(result).toHaveLength(1);
    expect(result[0]).toMatchObject({ label: "Valid", value: "v" });
  });

  it("assigns unique ids to parsed options", () => {
    const result = parseOptions([
      { label: "A", value: "a" },
      { label: "B", value: "b" },
    ]);
    expect(result[0].id).not.toBe(result[1].id);
  });
});

describe("StepParamsEditor (P3 coverage)", () => {
  it("renders fallback textarea for unknown step type", () => {
    render(<StepParamsEditor type="unknown.type" paramsJson='{"key":"value"}' onChange={vi.fn()} />);
    const textarea = screen.getByRole<HTMLTextAreaElement>("textbox");
    expect(textarea.value).toBe('{"key":"value"}');
  });

  it("calls onChange with updated JSON for unknown type", () => {
    const onChange = vi.fn();
    render(<StepParamsEditor type="unknown.type" paramsJson="{}" onChange={onChange} />);
    fireEvent.change(screen.getByRole("textbox"), { target: { value: '{"x":1}' } });
    expect(onChange).toHaveBeenCalledWith('{"x":1}');
  });

  it("renders NOTIFY_USER form via StepParamsEditor", () => {
    render(<StepParamsEditor type={WORKFLOW_STEP_TYPE.NOTIFY_USER} paramsJson="{}" onChange={vi.fn()} />);
    expect(screen.getByText("chat.parameters.workflows.dialog.notifyUserLevel")).toBeInTheDocument();
  });

  it("renders GUARD_COOLDOWN form via StepParamsEditor", () => {
    render(<StepParamsEditor type={WORKFLOW_STEP_TYPE.GUARD_COOLDOWN} paramsJson="{}" onChange={vi.fn()} />);
    expect(screen.getByText("chat.parameters.workflows.dialog.guardCooldownMs")).toBeInTheDocument();
  });
});

describe("NotifyUserForm", () => {
  it("renders empty fields from empty paramsJson", () => {
    render(<NotifyUserForm paramsJson="{}" onChange={vi.fn()} />);
    expect(screen.getByText("chat.parameters.workflows.dialog.notifyUserLevel")).toBeInTheDocument();
    expect(screen.getByText("chat.parameters.workflows.dialog.notifyUserMessageTemplate")).toBeInTheDocument();
  });

  it("renders existing message_template value", () => {
    render(<NotifyUserForm paramsJson='{"level":"info","message_template":"Hello!"}' onChange={vi.fn()} />);
    expect(screen.getByRole<HTMLTextAreaElement>("textbox").value).toBe("Hello!");
  });

  it("serializes message_template change", () => {
    const onChange = vi.fn();
    render(<NotifyUserForm paramsJson='{"level":"info"}' onChange={onChange} />);
    fireEvent.change(screen.getByRole("textbox"), { target: { value: "Updated message" } });
    expect(lastJson(onChange)).toEqual({ level: "info", message_template: "Updated message" });
  });

  it("calls onChange with empty string when message is cleared and no level", () => {
    const onChange = vi.fn();
    render(<NotifyUserForm paramsJson='{"message_template":"text"}' onChange={onChange} />);
    fireEvent.change(screen.getByRole("textbox"), { target: { value: "" } });
    expect(onChange).toHaveBeenLastCalledWith("");
  });

  it("serializes level selection", async () => {
    const user = userEvent.setup();
    const onChange = vi.fn();
    render(<NotifyUserForm paramsJson="{}" onChange={onChange} />);
    await user.click(screen.getByRole("combobox"));
    await user.click(screen.getByRole("option", { name: "chat.parameters.workflows.dialog.notifyUserLevelWarning" }));
    expect(lastJson(onChange)).toEqual({ level: "warning" });
  });

  it("serializes error level selection", async () => {
    const user = userEvent.setup();
    const onChange = vi.fn();
    render(<NotifyUserForm paramsJson="{}" onChange={onChange} />);
    await user.click(screen.getByRole("combobox"));
    await user.click(screen.getByRole("option", { name: "chat.parameters.workflows.dialog.notifyUserLevelError" }));
    expect(lastJson(onChange)).toEqual({ level: "error" });
  });

  it("ignores unknown level values in paramsJson", () => {
    render(<NotifyUserForm paramsJson='{"level":"unknown","message_template":"msg"}' onChange={vi.fn()} />);
    expect(screen.getByRole<HTMLTextAreaElement>("textbox").value).toBe("msg");
  });
});

describe("GuardCooldownForm", () => {
  it("renders empty input from empty paramsJson", () => {
    render(<GuardCooldownForm paramsJson="{}" onChange={vi.fn()} />);
    expect(screen.getByRole<HTMLInputElement>("spinbutton").value).toBe("");
  });

  it("renders existing cooldown_ms value", () => {
    render(<GuardCooldownForm paramsJson='{"cooldown_ms":5000}' onChange={vi.fn()} />);
    expect(screen.getByRole<HTMLInputElement>("spinbutton").value).toBe("5000");
  });

  it("serializes valid cooldown_ms value", () => {
    const onChange = vi.fn();
    render(<GuardCooldownForm paramsJson="{}" onChange={onChange} />);
    fireEvent.change(screen.getByRole("spinbutton"), { target: { value: "3000" } });
    expect(lastJson(onChange)).toEqual({ cooldown_ms: 3000 });
  });

  it("clamps value to minimum 1", () => {
    const onChange = vi.fn();
    render(<GuardCooldownForm paramsJson="{}" onChange={onChange} />);
    fireEvent.change(screen.getByRole("spinbutton"), { target: { value: "0" } });
    expect(lastJson(onChange)).toEqual({ cooldown_ms: 1 });
  });

  it("clamps negative value to minimum 1", () => {
    const onChange = vi.fn();
    render(<GuardCooldownForm paramsJson="{}" onChange={onChange} />);
    fireEvent.change(screen.getByRole("spinbutton"), { target: { value: "-10" } });
    expect(lastJson(onChange)).toEqual({ cooldown_ms: 1 });
  });

  it("calls onChange with empty string when input is cleared", () => {
    const onChange = vi.fn();
    render(<GuardCooldownForm paramsJson='{"cooldown_ms":3000}' onChange={onChange} />);
    fireEvent.change(screen.getByRole("spinbutton"), { target: { value: "" } });
    expect(onChange).toHaveBeenLastCalledWith("");
  });

  it("shows description text", () => {
    render(<GuardCooldownForm paramsJson="{}" onChange={vi.fn()} />);
    expect(screen.getByText("chat.parameters.workflows.dialog.guardCooldownDescription")).toBeInTheDocument();
  });

  it("shows guard_cooldown via StepParamsEditor", () => {
    render(
      <StepParamsEditor
        type={WORKFLOW_STEP_TYPE.GUARD_COOLDOWN}
        paramsJson='{"cooldown_ms":1000}'
        onChange={vi.fn()}
      />,
    );
    expect(screen.getByRole<HTMLInputElement>("spinbutton").value).toBe("1000");
  });
});

describe("ShowInteractionForm (additional coverage)", () => {
  it("serializes CONFIRMATION kind", async () => {
    const user = userEvent.setup();
    const onChange = vi.fn();
    render(<ShowInteractionForm paramsJson='{"interaction_id":"x"}' onChange={onChange} />);
    const comboboxes = screen.getAllByRole("combobox");
    await user.click(comboboxes[0]);
    await user.click(
      screen.getByRole("option", { name: "chat.parameters.workflows.dialog.showInteractionKindConfirmation" }),
    );
    const parsed = lastJson(onChange);
    expect(parsed.interaction_kind).toBe("confirmation");
  });

  it("shows action field for DISPLAY kind (DISPLAY is not selection/input)", () => {
    render(<ShowInteractionForm paramsJson='{"interaction_id":"x","interaction_kind":"display"}' onChange={vi.fn()} />);
    expect(screen.getByText("chat.parameters.workflows.dialog.showInteractionAction")).toBeInTheDocument();
  });

  it("serializes description field change", () => {
    const onChange = vi.fn();
    render(<ShowInteractionForm paramsJson='{"interaction_id":"x"}' onChange={onChange} />);
    const textboxes = screen.getAllByRole("textbox");
    fireEvent.change(textboxes[3], { target: { value: "My description" } });
    const parsed = lastJson(onChange);
    expect(parsed.description).toBe("My description");
  });

  it("serializes title field change", () => {
    const onChange = vi.fn();
    render(<ShowInteractionForm paramsJson='{"interaction_id":"x"}' onChange={onChange} />);
    const textboxes = screen.getAllByRole("textbox");
    fireEvent.change(textboxes[2], { target: { value: "My Title" } });
    const parsed = lastJson(onChange);
    expect(parsed.title).toBe("My Title");
  });
});

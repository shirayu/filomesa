import { fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { createInvalidPayload } from "@/test/utils/raw-boundary";
import { INTERACTION_KIND, WORKFLOW_STEP_TYPE } from "@/types/workflow/contracts.gen";
import { AppendRequestMessageForm } from "./AppendRequestMessageForm";
import { ControlPauseGenerationForm } from "./ControlPauseGenerationForm";
import { ControlResumeGenerationForm } from "./ControlResumeGenerationForm";
import { GuardMaxRunsForm } from "./GuardMaxRunsForm";
import { SetSystemForm } from "./SetSystemForm";
import { ShowInteractionForm } from "./ShowInteractionForm";
import { TransformTextListForm } from "./TransformTextListForm";

vi.mock("react-i18next", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-i18next")>()),
  useTranslation: () => ({
    t: (key: string, params?: Record<string, unknown>) => (params ? `${key}:${JSON.stringify(params)}` : key),
  }),
}));

const lastJson = (onChange: ReturnType<typeof vi.fn>): Record<string, unknown> => {
  const raw = onChange.mock.calls.at(-1)?.[0];
  if (typeof raw !== "string") throw new Error("expected serialized workflow parameters");
  return createInvalidPayload<Record<string, unknown>>(JSON.parse(raw));
};

describe("GuardMaxRunsForm", () => {
  it("renders current max_runs value", () => {
    render(<GuardMaxRunsForm paramsJson='{"max_runs":3}' onChange={vi.fn()} />);
    expect(screen.getByRole<HTMLInputElement>("spinbutton").value).toBe("3");
  });

  it("serializes valid positive integer input", () => {
    const onChange = vi.fn();
    render(<GuardMaxRunsForm paramsJson='{"max_runs":1}' onChange={onChange} />);
    fireEvent.change(screen.getByRole("spinbutton"), { target: { value: "5" } });
    expect(lastJson(onChange)).toEqual({ max_runs: 5 });
  });

  it("clamps value to minimum 1", () => {
    const onChange = vi.fn();
    render(<GuardMaxRunsForm paramsJson='{"max_runs":1}' onChange={onChange} />);
    fireEvent.change(screen.getByRole("spinbutton"), { target: { value: "0" } });
    expect(lastJson(onChange)).toEqual({ max_runs: 1 });
  });

  it("calls onChange with empty string when input is cleared", () => {
    const onChange = vi.fn();
    render(<GuardMaxRunsForm paramsJson='{"max_runs":3}' onChange={onChange} />);
    fireEvent.change(screen.getByRole("spinbutton"), { target: { value: "" } });
    expect(onChange).toHaveBeenLastCalledWith("");
  });
});

describe("SetSystemForm", () => {
  it("renders current content_template", () => {
    render(<SetSystemForm paramsJson='{"content_template":"Hello {{name}}"}' onChange={vi.fn()} />);
    expect(screen.getByRole<HTMLTextAreaElement>("textbox").value).toBe("Hello {{name}}");
  });

  it("serializes content_template on change", () => {
    const onChange = vi.fn();
    render(<SetSystemForm paramsJson="{}" onChange={onChange} />);
    fireEvent.change(screen.getByRole("textbox"), { target: { value: "new content" } });
    expect(lastJson(onChange)).toEqual({ content_template: "new content" });
  });

  it("calls onChange with empty string when textarea is cleared", () => {
    const onChange = vi.fn();
    render(<SetSystemForm paramsJson='{"content_template":"text"}' onChange={onChange} />);
    fireEvent.change(screen.getByRole("textbox"), { target: { value: "" } });
    expect(onChange).toHaveBeenLastCalledWith("");
  });
});

describe("AppendRequestMessageForm", () => {
  it("renders default role as user", () => {
    render(<AppendRequestMessageForm paramsJson="{}" onChange={vi.fn()} />);
    expect(screen.getByRole("combobox")).toHaveTextContent("user");
  });

  it("serializes role change to assistant", async () => {
    const user = userEvent.setup();
    const onChange = vi.fn();
    render(<AppendRequestMessageForm paramsJson='{"role":"user","content_template":"hi"}' onChange={onChange} />);
    await user.click(screen.getByRole("combobox"));
    await user.click(screen.getByRole("option", { name: "assistant" }));
    expect(lastJson(onChange)).toMatchObject({
      role: "assistant",
      content_template: "hi",
    });
  });

  it("serializes content_template on change", () => {
    const onChange = vi.fn();
    render(<AppendRequestMessageForm paramsJson='{"role":"user"}' onChange={onChange} />);
    fireEvent.change(screen.getByRole("textbox"), { target: { value: "{{message}}" } });
    expect(lastJson(onChange)).toEqual({
      role: "user",
      content_template: "{{message}}",
    });
  });

  it("includes content_template even when empty as long as role is set", () => {
    const onChange = vi.fn();
    render(<AppendRequestMessageForm paramsJson='{"role":"user","content_template":"text"}' onChange={onChange} />);
    fireEvent.change(screen.getByRole("textbox"), { target: { value: "" } });
    const parsed = lastJson(onChange);
    expect(parsed.role).toBe("user");
    expect(parsed.content_template).toBe("");
  });
});

describe("ControlPauseGenerationForm", () => {
  it("shows guard warning when no GUARD_MAX_RUNS step is present", () => {
    render(<ControlPauseGenerationForm workflowStepTypes={[]} />);
    expect(screen.getByText("chat.parameters.workflows.dialog.validation.guardMaxRunsRequired")).toBeInTheDocument();
  });

  it("hides guard warning when GUARD_MAX_RUNS step is present", () => {
    render(<ControlPauseGenerationForm workflowStepTypes={[WORKFLOW_STEP_TYPE.GUARD_MAX_RUNS]} />);
    expect(
      screen.queryByText("chat.parameters.workflows.dialog.validation.guardMaxRunsRequired"),
    ).not.toBeInTheDocument();
  });

  it("shows description text", () => {
    render(<ControlPauseGenerationForm />);
    expect(screen.getByText("chat.parameters.workflows.dialog.pauseGenerationDescription")).toBeInTheDocument();
  });
});

describe("ControlResumeGenerationForm", () => {
  it("renders description text", () => {
    render(<ControlResumeGenerationForm />);
    expect(screen.getByText("chat.parameters.workflows.dialog.resumeGenerationDescription")).toBeInTheDocument();
  });

  it("renders re-entry hint", () => {
    render(<ControlResumeGenerationForm />);
    expect(screen.getByText("chat.parameters.workflows.dialog.resumeGenerationReentryHint")).toBeInTheDocument();
  });
});

describe("ShowInteractionForm", () => {
  it("renders empty fields from empty paramsJson", () => {
    render(<ShowInteractionForm paramsJson="{}" onChange={vi.fn()} />);
    const textboxes = screen.getAllByRole<HTMLInputElement>("textbox");
    expect(textboxes[0].value).toBe("");
  });

  it("renders current values from paramsJson", () => {
    const params = JSON.stringify({
      interaction_id: "my-id",
      label: "Click me",
      title: "My Title",
    });
    render(<ShowInteractionForm paramsJson={params} onChange={vi.fn()} />);
    expect(screen.getByDisplayValue("my-id")).toBeInTheDocument();
    expect(screen.getByDisplayValue("Click me")).toBeInTheDocument();
    expect(screen.getByDisplayValue("My Title")).toBeInTheDocument();
  });

  it("serializes interaction_id change", () => {
    const onChange = vi.fn();
    render(<ShowInteractionForm paramsJson="{}" onChange={onChange} />);
    const textboxes = screen.getAllByRole("textbox");
    fireEvent.change(textboxes[0], { target: { value: "my-interaction" } });
    const parsed = lastJson(onChange);
    expect(parsed.interaction_id).toBe("my-interaction");
  });

  it("shows action field for ACTION kind (default)", () => {
    render(<ShowInteractionForm paramsJson="{}" onChange={vi.fn()} />);
    expect(screen.getByText("chat.parameters.workflows.dialog.showInteractionAction")).toBeInTheDocument();
  });

  it("serializes SELECTION kind on change", async () => {
    const user = userEvent.setup();
    const onChange = vi.fn();
    render(<ShowInteractionForm paramsJson='{"interaction_id":"x"}' onChange={onChange} />);
    const comboboxes = screen.getAllByRole("combobox");
    await user.click(comboboxes[0]);
    await user.click(
      screen.getByRole("option", { name: "chat.parameters.workflows.dialog.showInteractionKindSelection" }),
    );
    const parsed = lastJson(onChange);
    expect(parsed.interaction_kind).toBe(INTERACTION_KIND.SELECTION);
  });

  it("shows options field when rendered with SELECTION kind", () => {
    render(
      <ShowInteractionForm
        paramsJson={JSON.stringify({ interaction_kind: INTERACTION_KIND.SELECTION })}
        onChange={vi.fn()}
      />,
    );
    expect(screen.getByText("chat.parameters.workflows.dialog.showInteractionOptions")).toBeInTheDocument();
    expect(screen.getByText("chat.parameters.workflows.dialog.showInteractionOptionsFrom")).toBeInTheDocument();
    expect(screen.queryByText("chat.parameters.workflows.dialog.showInteractionAction")).not.toBeInTheDocument();
  });

  it("serializes options_from for SELECTION kind", () => {
    const onChange = vi.fn();
    const params = JSON.stringify({
      interaction_kind: INTERACTION_KIND.SELECTION,
      component: "button_group",
      label: "Choose",
    });
    render(<ShowInteractionForm paramsJson={params} onChange={onChange} />);

    fireEvent.change(
      screen.getByPlaceholderText("chat.parameters.workflows.dialog.showInteractionOptionsFromPlaceholder"),
      {
        target: { value: "vars.suggestions" },
      },
    );

    const parsed = lastJson(onChange);
    expect(parsed.options_from).toEqual({ var: "vars.suggestions" });
    expect(parsed.options).toBeUndefined();
  });

  it("serializes INPUT kind on change", async () => {
    const user = userEvent.setup();
    const onChange = vi.fn();
    render(<ShowInteractionForm paramsJson='{"interaction_id":"x"}' onChange={onChange} />);
    const comboboxes = screen.getAllByRole("combobox");
    await user.click(comboboxes[0]);
    await user.click(screen.getByRole("option", { name: "chat.parameters.workflows.dialog.showInteractionKindInput" }));
    const parsed = lastJson(onChange);
    expect(parsed.interaction_kind).toBe(INTERACTION_KIND.INPUT);
  });

  it("shows placeholder field when rendered with INPUT kind", () => {
    render(
      <ShowInteractionForm
        paramsJson={JSON.stringify({ interaction_kind: INTERACTION_KIND.INPUT })}
        onChange={vi.fn()}
      />,
    );
    expect(screen.getByText("chat.parameters.workflows.dialog.showInteractionPlaceholder")).toBeInTheDocument();
    expect(screen.queryByText("chat.parameters.workflows.dialog.showInteractionAction")).not.toBeInTheDocument();
  });

  it("serializes DISPLAY kind (no action/options/placeholder)", async () => {
    const user = userEvent.setup();
    const onChange = vi.fn();
    render(<ShowInteractionForm paramsJson='{"interaction_id":"x"}' onChange={onChange} />);
    const comboboxes = screen.getAllByRole("combobox");
    await user.click(comboboxes[0]);
    await user.click(
      screen.getByRole("option", { name: "chat.parameters.workflows.dialog.showInteractionKindDisplay" }),
    );
    const parsed = lastJson(onChange);
    expect(parsed.interaction_kind).toBe(INTERACTION_KIND.DISPLAY);
    expect(parsed.payload).toBeUndefined();
    expect(parsed.options).toBeUndefined();
    expect(parsed.placeholder).toBeUndefined();
  });

  it("toggles clear_on_action switch", async () => {
    const user = userEvent.setup();
    const onChange = vi.fn();
    render(<ShowInteractionForm paramsJson='{"interaction_id":"x","label":"y"}' onChange={onChange} />);
    await user.click(screen.getByRole("switch"));
    const parsed = lastJson(onChange);
    expect(parsed.clear_on_action).toBe(false);
  });

  it("renders with existing SELECTION kind showing options editor", () => {
    const params = JSON.stringify({
      interaction_kind: INTERACTION_KIND.SELECTION,
      label: "Choose",
      options: [{ label: "A", value: "a" }],
    });
    render(<ShowInteractionForm paramsJson={params} onChange={vi.fn()} />);
    expect(screen.getByDisplayValue("A")).toBeInTheDocument();
    expect(screen.getByDisplayValue("a")).toBeInTheDocument();
  });

  it("renders with existing SELECTION options_from", () => {
    const params = JSON.stringify({
      interaction_kind: INTERACTION_KIND.SELECTION,
      label: "Choose",
      options_from: { var: "vars.suggestions" },
    });
    render(<ShowInteractionForm paramsJson={params} onChange={vi.fn()} />);
    expect(screen.getByDisplayValue("vars.suggestions")).toBeInTheDocument();
    expect(screen.queryByText("chat.parameters.workflows.dialog.showInteractionOptions")).not.toBeInTheDocument();
  });
});

describe("TransformTextListForm", () => {
  it("renders empty input from empty paramsJson", () => {
    render(<TransformTextListForm paramsJson="{}" onChange={vi.fn()} />);
    expect(screen.getByRole<HTMLTextAreaElement>("textbox").value).toBe("");
  });

  it("renders current input value", () => {
    render(
      <TransformTextListForm
        paramsJson={JSON.stringify({ input: "{{vars.llm_output}}", split: "lines" })}
        onChange={vi.fn()}
      />,
    );
    expect(screen.getByDisplayValue("{{vars.llm_output}}")).toBeInTheDocument();
  });

  it("serializes input change", () => {
    const onChange = vi.fn();
    render(<TransformTextListForm paramsJson="{}" onChange={onChange} />);
    fireEvent.change(screen.getByRole("textbox"), { target: { value: "{{vars.text}}" } });
    const parsed = lastJson(onChange);
    expect(parsed.input).toBe("{{vars.text}}");
    expect(parsed.split).toBe("lines");
  });

  it("defaults trim and drop_empty to true", () => {
    const onChange = vi.fn();
    render(<TransformTextListForm paramsJson="{}" onChange={onChange} />);
    fireEvent.change(screen.getByRole("textbox"), { target: { value: "text" } });
    const parsed = lastJson(onChange);
    expect(parsed.trim).toBe(true);
    expect(parsed.drop_empty).toBe(true);
  });

  it("toggles trim switch", async () => {
    const user = userEvent.setup();
    const onChange = vi.fn();
    render(
      <TransformTextListForm
        paramsJson={JSON.stringify({ input: "x", split: "lines", trim: true })}
        onChange={onChange}
      />,
    );
    const switches = screen.getAllByRole("switch");
    await user.click(switches[0]);
    const parsed = lastJson(onChange);
    expect(parsed.trim).toBe(false);
  });

  it("toggles drop_empty switch", async () => {
    const user = userEvent.setup();
    const onChange = vi.fn();
    render(
      <TransformTextListForm
        paramsJson={JSON.stringify({ input: "x", split: "lines", drop_empty: true })}
        onChange={onChange}
      />,
    );
    const switches = screen.getAllByRole("switch");
    await user.click(switches[1]);
    const parsed = lastJson(onChange);
    expect(parsed.drop_empty).toBe(false);
  });

  it("serializes max_items as integer", () => {
    const onChange = vi.fn();
    render(<TransformTextListForm paramsJson="{}" onChange={onChange} />);
    fireEvent.change(screen.getByRole("spinbutton"), { target: { value: "5" } });
    const parsed = lastJson(onChange);
    expect(parsed.max_items).toBe(5);
  });

  it("omits max_items when input is cleared", () => {
    const onChange = vi.fn();
    render(
      <TransformTextListForm
        paramsJson={JSON.stringify({ input: "x", split: "lines", max_items: 3 })}
        onChange={onChange}
      />,
    );
    fireEvent.change(screen.getByRole("spinbutton"), { target: { value: "" } });
    const parsed = lastJson(onChange);
    expect(parsed.max_items).toBeUndefined();
  });

  it("renders existing max_items value", () => {
    render(
      <TransformTextListForm
        paramsJson={JSON.stringify({ input: "x", split: "lines", max_items: 3 })}
        onChange={vi.fn()}
      />,
    );
    expect(screen.getByRole<HTMLInputElement>("spinbutton").value).toBe("3");
  });
});

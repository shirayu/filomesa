import { fireEvent, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { describe, expect, it, vi } from "vitest";
import { SetChatParamsForm } from "./SetChatParamsForm";
import { SetChatPromptConfigForm } from "./SetChatPromptConfigForm";
import { SetRequestContextForm } from "./SetRequestContextForm";
import { SetVarForm } from "./SetVarForm";
import { TransformTextForm } from "./TransformTextForm";
import {
  createOperationKeys,
  getDefaultOperationByType,
  moveItem,
  parseOperation,
  serializeOperation,
} from "./TransformTextOperationModel";

vi.mock("react-i18next", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-i18next")>()),
  useTranslation: () => ({
    t: (key: string, params?: Record<string, unknown>) => (params ? `${key}:${JSON.stringify(params)}` : key),
  }),
}));

const lastJson = (mock: ReturnType<typeof vi.fn>) => JSON.parse(String(mock.mock.calls.at(-1)?.[0] ?? "{}"));

const StatefulRequestContext = ({ onUpdate }: { onUpdate: (json: string) => void }) => {
  const [paramsJson, setParamsJson] = useState('{"request_messages":[]}');
  return (
    <SetRequestContextForm
      paramsJson={paramsJson}
      onChange={(next) => {
        onUpdate(next);
        setParamsJson(next);
      }}
    />
  );
};

describe("workflow step parameter forms", () => {
  it.each([
    ["is missing", '{"name":"answer","value":1}'],
    ["is null", '{"name":"answer","value":1,"from":null}'],
    ["is an array", '{"name":"answer","value":1,"from":[]}'],
    ["is a primitive", '{"name":"answer","value":1,"from":"not-a-reference"}'],
  ])("preserves set.var literal values when from %s", (_fromState, paramsJson) => {
    const onChange = vi.fn();
    render(<SetVarForm paramsJson={paramsJson} onChange={onChange} />);

    fireEvent.change(screen.getAllByRole("textbox")[0], { target: { value: "result" } });

    expect(lastJson(onChange)).toEqual({ name: "result", value: 1 });
  });

  it("clears set.var JSON when the variable name is empty", () => {
    const onChange = vi.fn();
    render(<SetVarForm paramsJson='{"name":"answer","value":1}' onChange={onChange} />);

    fireEvent.change(screen.getAllByRole("textbox")[0], { target: { value: "" } });

    expect(onChange).toHaveBeenLastCalledWith("");
  });

  it("serializes set.var from-var source after switching modes", async () => {
    const user = userEvent.setup();
    const onChange = vi.fn();
    render(<SetVarForm paramsJson='{"name":"answer","value":"ok"}' onChange={onChange} />);

    await user.click(screen.getByRole("combobox"));
    await user.click(screen.getByRole("option", { name: "chat.parameters.workflows.dialog.varSourceFromVar" }));
    expect(lastJson(onChange)).toEqual({ name: "answer" });
  });

  it("serializes set.var from-var path updates", () => {
    const onChange = vi.fn();
    render(<SetVarForm paramsJson='{"name":"answer","from":{"var":"old.path"}}' onChange={onChange} />);

    fireEvent.change(screen.getAllByRole("textbox")[1], { target: { value: "event.chat.message" } });

    expect(lastJson(onChange)).toEqual({ name: "answer", from: { var: "event.chat.message" } });
  });

  it("keeps invalid request context JSON local and reports the validation message", async () => {
    const user = userEvent.setup();
    const onChange = vi.fn();
    render(<SetRequestContextForm paramsJson="{}" onChange={onChange} />);

    await user.click(screen.getAllByRole("switch")[0]);
    expect(lastJson(onChange)).toEqual({ request_messages: [] });

    await user.clear(screen.getByRole("textbox"));
    await user.type(screen.getByRole("textbox"), "{{");

    expect(
      screen.getByText("chat.parameters.workflows.dialog.requestContextRequestMessagesInvalid"),
    ).toBeInTheDocument();
    expect(lastJson(onChange)).toEqual({ request_messages: [] });
  });

  it("keeps the request context text while its parsed value updates the parent", async () => {
    const user = userEvent.setup();
    const updates: string[] = [];

    render(<StatefulRequestContext onUpdate={(next) => updates.push(next)} />);
    const textbox = screen.getByRole("textbox");
    await user.click(textbox);
    fireEvent.change(textbox, { target: { value: '[{"role":"user","content":"x"}]' } });

    expect(textbox).toHaveValue('[{"role":"user","content":"x"}]');
    expect(document.activeElement).toBe(textbox);
    expect(JSON.parse(updates.at(-1) ?? "{}")).toEqual({ request_messages: [{ role: "user", content: "x" }] });
  });

  it("serializes request context object sections independently", async () => {
    const user = userEvent.setup();
    const onChange = vi.fn();
    render(<SetRequestContextForm paramsJson="{}" onChange={onChange} />);

    await user.click(screen.getAllByRole("switch")[1]);
    expect(lastJson(onChange)).toEqual({ chat_params: {} });

    fireEvent.change(screen.getByRole("textbox"), { target: { value: '{"temperature":0.2}' } });
    expect(lastJson(onChange)).toEqual({ chat_params: { temperature: 0.2 } });
  });

  it("validates and serializes chat prompt config request context", async () => {
    const user = userEvent.setup();
    const onChange = vi.fn();
    render(<SetRequestContextForm paramsJson="{}" onChange={onChange} />);

    await user.click(screen.getAllByRole("switch")[2]);
    expect(lastJson(onChange)).toEqual({ chat_prompt_config: {} });

    fireEvent.change(screen.getByRole("textbox"), { target: { value: "[]" } });
    expect(
      screen.getByText("chat.parameters.workflows.dialog.requestContextChatPromptConfigInvalid"),
    ).toBeInTheDocument();

    fireEvent.change(screen.getByRole("textbox"), { target: { value: '{"history_message_count":2}' } });
    expect(lastJson(onChange)).toEqual({ chat_prompt_config: { history_message_count: 2 } });
  });

  it("toggles chat params patch fields and ignores invalid logit bias JSON", async () => {
    const user = userEvent.setup();
    const onChange = vi.fn();
    render(<SetChatParamsForm paramsJson="{}" onChange={onChange} />);

    await user.click(screen.getAllByRole("button", { name: /^chat\.parameters\.showParameter:/ })[0]);
    expect(lastJson(onChange)).toEqual({ patch: { temperature: 1 } });

    await user.click(screen.getAllByRole("button", { name: /^chat\.parameters\.showParameter:/ }).at(-1)!);
    expect(lastJson(onChange)).toEqual({ patch: { logit_bias: {} } });
  });

  it("ignores invalid chat params logit bias JSON while the field is visible", () => {
    const onChange = vi.fn();
    render(<SetChatParamsForm paramsJson='{"patch":{"logit_bias":{}}}' onChange={onChange} />);

    fireEvent.change(screen.getByRole("textbox"), { target: { value: "{" } });
    expect(onChange).not.toHaveBeenCalled();
  });

  it("updates and removes visible chat params patch fields", async () => {
    const user = userEvent.setup();
    const onChange = vi.fn();
    render(
      <SetChatParamsForm
        paramsJson='{"patch":{"temperature":0.7,"logprobs":false,"logit_bias":{"42":1}}}'
        onChange={onChange}
      />,
    );

    fireEvent.change(screen.getByRole("spinbutton"), { target: { value: "1.2" } });
    expect(lastJson(onChange)).toEqual({ patch: { temperature: 1.2, logprobs: false, logit_bias: { 42: 1 } } });

    await user.click(screen.getByRole("checkbox"));
    expect(lastJson(onChange)).toEqual({ patch: { temperature: 0.7, logprobs: true, logit_bias: { 42: 1 } } });

    fireEvent.change(screen.getByRole("textbox"), { target: { value: "" } });
    expect(lastJson(onChange)).toEqual({ patch: { temperature: 0.7, logprobs: false } });

    await user.click(screen.getAllByRole("button", { name: /^chat\.parameters\.resetParameter:/ })[0]);
    expect(lastJson(onChange)).toEqual({ patch: { logprobs: false, logit_bias: { 42: 1 } } });
  });

  it("clicking the logprobs label when logprobs is already visible does not toggle it off", async () => {
    const user = userEvent.setup();
    const onChange = vi.fn();
    render(<SetChatParamsForm paramsJson='{"patch":{"logprobs":false}}' onChange={onChange} />);

    // logprobs is already visible — clicking the label should be a no-op
    const logprobsLabel = screen.getByText("chat.parameters.logprobs");
    await user.click(logprobsLabel);

    expect(onChange).not.toHaveBeenCalled();
  });

  it("clears logit_bias from patch when the textarea is cleared", () => {
    const onChange = vi.fn();
    render(<SetChatParamsForm paramsJson='{"patch":{"logit_bias":{"42":1}}}' onChange={onChange} />);

    fireEvent.change(screen.getByRole("textbox"), { target: { value: "" } });
    // patch becomes empty → serializePatch returns ""
    expect(onChange).toHaveBeenLastCalledWith("");
  });

  it("updates prompt config history and removes empty manual template", async () => {
    const user = userEvent.setup();
    const onChange = vi.fn();
    render(<SetChatPromptConfigForm paramsJson="{}" onChange={onChange} />);

    await user.click(screen.getAllByRole("button", { name: /^chat\.parameters\.showParameter:/ })[0]);
    expect(lastJson(onChange)).toEqual({ patch: { history_message_count: 10 } });
  });

  it("removes the prompt config manual template when its last field is reset", async () => {
    const user = userEvent.setup();
    const onChange = vi.fn();
    render(
      <SetChatPromptConfigForm
        paramsJson='{"patch":{"manual_prompt_template":{"before_system":""}}}'
        onChange={onChange}
      />,
    );

    await user.click(screen.getAllByRole("button", { name: /^chat\.parameters\.resetParameter:/ })[0]);
    expect(onChange).toHaveBeenLastCalledWith("");
  });

  it("updates visible prompt config history and template text", () => {
    const onChange = vi.fn();
    render(
      <SetChatPromptConfigForm
        paramsJson='{"patch":{"history_message_count":3,"manual_prompt_template":{"before_user":"old"}}}'
        onChange={onChange}
      />,
    );

    fireEvent.change(screen.getByRole("spinbutton"), { target: { value: "" } });
    expect(lastJson(onChange)).toEqual({
      patch: { history_message_count: null, manual_prompt_template: { before_user: "old" } },
    });

    fireEvent.change(screen.getByRole("textbox"), { target: { value: "new" } });
    expect(lastJson(onChange)).toEqual({
      patch: { history_message_count: 3, manual_prompt_template: { before_user: "new" } },
    });
  });

  it("serializes transform text input and operation list changes", async () => {
    const user = userEvent.setup();
    const onChange = vi.fn();
    render(<TransformTextForm paramsJson="{}" onChange={onChange} />);

    fireEvent.change(screen.getByRole("textbox"), { target: { value: "{{message}}" } });
    expect(lastJson(onChange)).toEqual({ input: "{{message}}" });

    await user.click(screen.getByRole("button", { name: /transformTextAddOperation/ }));
    expect(lastJson(onChange)).toEqual({ operations: [{ type: "regex_extract", pattern: "" }] });
  });

  it("renders and updates transform operation type-specific fields", async () => {
    const user = userEvent.setup();
    const onChange = vi.fn();
    render(
      <TransformTextForm
        paramsJson='{"input":"abc","operations":[{"type":"take_prefix","max_chars":5}]}'
        onChange={onChange}
      />,
    );

    fireEvent.change(screen.getByRole("spinbutton"), { target: { value: "0" } });
    expect(lastJson(onChange)).toEqual({ input: "abc", operations: [{ type: "take_prefix", max_chars: 1 }] });

    await user.click(screen.getByRole("combobox"));
    await user.click(screen.getByRole("option", { name: "regex_replace" }));
    expect(lastJson(onChange)).toEqual({
      input: "abc",
      operations: [{ type: "regex_replace", pattern: "", replacement: "" }],
    });
  });

  it("updates regex extract optional fields", () => {
    const onChange = vi.fn();
    render(
      <TransformTextForm
        paramsJson='{"input":"abc","operations":[{"type":"regex_extract","pattern":"a","flags":"g","group":1,"fallback":"x"}]}'
        onChange={onChange}
      />,
    );
    const textboxes = screen.getAllByRole("textbox");

    fireEvent.change(textboxes[2], { target: { value: "" } });
    expect(lastJson(onChange)).toEqual({
      input: "abc",
      operations: [{ type: "regex_extract", pattern: "a", group: 1, fallback: "x" }],
    });

    fireEvent.change(screen.getByRole("spinbutton"), { target: { value: "" } });
    expect(lastJson(onChange)).toEqual({
      input: "abc",
      operations: [{ type: "regex_extract", pattern: "a", flags: "g", fallback: "x" }],
    });

    fireEvent.change(textboxes[3], { target: { value: "" } });
    expect(lastJson(onChange)).toEqual({
      input: "abc",
      operations: [{ type: "regex_extract", pattern: "a", flags: "g", group: 1 }],
    });
  });

  it("updates, moves, and removes transform operations", async () => {
    const user = userEvent.setup();
    const onChange = vi.fn();
    render(
      <TransformTextForm
        paramsJson='{"input":"abc","operations":[{"type":"regex_replace","pattern":"a","replacement":"b"},{"type":"take_prefix","max_chars":2}]}'
        onChange={onChange}
      />,
    );

    fireEvent.change(screen.getAllByRole("textbox")[3], { target: { value: "c" } });
    expect(lastJson(onChange)).toEqual({
      input: "abc",
      operations: [
        { type: "regex_replace", pattern: "a", replacement: "c" },
        { type: "take_prefix", max_chars: 2 },
      ],
    });

    const cards = screen.getAllByText(/transformTextOperationLabel/).map((label) => label.closest(".space-y-2"));
    const firstCard = cards[0];
    if (!(firstCard instanceof HTMLElement)) throw new Error("transform operation card not found");
    await user.click(within(firstCard).getAllByRole("button")[1]);
    expect(lastJson(onChange)).toEqual({
      input: "abc",
      operations: [
        { type: "take_prefix", max_chars: 2 },
        { type: "regex_replace", pattern: "a", replacement: "b" },
      ],
    });

    await user.click(within(firstCard).getAllByRole("button")[2]);
    expect(lastJson(onChange)).toEqual({
      input: "abc",
      operations: [{ type: "take_prefix", max_chars: 2 }],
    });
  });
});

describe("TransformTextOperationEditor utilities", () => {
  it("normalizes operation parsing and serialization defaults", () => {
    expect(parseOperation(null)).toEqual({ type: "regex_extract", pattern: "" });
    expect(parseOperation({ type: "take_prefix", max_chars: 0 })).toEqual({ type: "take_prefix", max_chars: 0 });
    expect(serializeOperation({ type: "take_prefix", max_chars: 0 })).toEqual({ type: "take_prefix", max_chars: 1 });
    expect(getDefaultOperationByType("regex_replace")).toEqual({ type: "regex_replace", pattern: "", replacement: "" });
  });

  it("moves operation items and creates stable duplicate keys", () => {
    expect(moveItem(["a", "b", "c"], 0, 2)).toEqual(["b", "c", "a"]);

    const keys = createOperationKeys([
      { type: "regex_extract", pattern: "" },
      { type: "regex_extract", pattern: "" },
    ]);
    expect(keys[0]).not.toBe(keys[1]);
    expect(keys[0]).toContain(":1");
    expect(keys[1]).toContain(":2");
  });
});

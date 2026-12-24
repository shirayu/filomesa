import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { describe, expect, it, vi } from "vitest";
import { ExtractJsonPathForm } from "./ExtractJsonPathForm";
import { SetChatParamsForm } from "./SetChatParamsForm";
import { SetVarForm } from "./SetVarForm";

vi.mock("react-i18next", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-i18next")>()),
  useTranslation: () => ({ t: (key: string) => key }),
}));

type StepForm = (props: { paramsJson: string; onChange: (json: string) => void }) => React.ReactNode;

/** Feeds the serialized params back to the form, as the workflow editor does while the user types. */
const renderStateful = (Form: StepForm, initialParamsJson: string) => {
  const latest = { paramsJson: initialParamsJson };
  const Harness = () => {
    const [paramsJson, setParamsJson] = useState(initialParamsJson);
    return (
      <Form
        paramsJson={paramsJson}
        onChange={(next) => {
          latest.paramsJson = next;
          setParamsJson(next);
        }}
      />
    );
  };
  render(<Harness />);
  return { params: (): unknown => JSON.parse(latest.paramsJson || "{}") };
};

describe("workflow step JSON value typing", () => {
  it("keeps a typed set.var string as typed", async () => {
    const user = userEvent.setup();
    const form = renderStateful(SetVarForm, '{"name":"answer"}');
    const value = screen.getByPlaceholderText("chat.parameters.workflows.dialog.varValuePlaceholder");

    await user.type(value, "abc");

    expect(value).toHaveValue("abc");
    expect(form.params()).toEqual({ name: "answer", value: "abc" });
  });

  it("keeps a set.var value typed before the variable name", async () => {
    const user = userEvent.setup();
    const form = renderStateful(SetVarForm, "");

    await user.type(screen.getByPlaceholderText("chat.parameters.workflows.dialog.varValuePlaceholder"), "42");
    await user.type(screen.getByPlaceholderText("chat.parameters.workflows.dialog.varNamePlaceholder"), "n");

    expect(form.params()).toEqual({ name: "n", value: 42 });
  });

  it("keeps a typed extract.json_path input object as typed", async () => {
    const user = userEvent.setup();
    const form = renderStateful(ExtractJsonPathForm, "");
    const input = screen.getByPlaceholderText("chat.parameters.workflows.dialog.extractJsonPathInputPlaceholder");

    await user.type(input, '{{"a": [[1]}');

    expect(input).toHaveValue('{"a": [1]}');
    expect(form.params()).toEqual({ input: { a: [1] } });
  });

  it("lets a logit_bias object be typed and flags it while incomplete", async () => {
    const user = userEvent.setup();
    const form = renderStateful(SetChatParamsForm, '{"patch":{"logit_bias":{}}}');
    const textbox = screen.getByRole("textbox");

    await user.type(textbox, '{{"42": -1', { initialSelectionStart: 0, initialSelectionEnd: 2 });
    expect(screen.getByRole("alert")).toHaveTextContent("chat.parameters.workflows.dialog.logitBiasInvalid");
    await user.type(textbox, "}");

    expect(textbox).toHaveValue('{"42": -1}');
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    expect(form.params()).toEqual({ patch: { logit_bias: { 42: -1 } } });
  });
});

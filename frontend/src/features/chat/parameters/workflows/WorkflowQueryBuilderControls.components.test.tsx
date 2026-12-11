import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { render } from "@/test/utils/test-utils";
import { RQB_CONTROL_ELEMENTS } from "./WorkflowQueryBuilderControls";

const {
  addRuleAction: RqbActionButton,
  removeRuleAction: RqbRemoveButton,
  fieldSelector: RqbSelector,
} = RQB_CONTROL_ELEMENTS;

const baseActionProps = {
  label: "Add rule",
  handleOnClick: vi.fn(),
  disabled: false,
  className: "",
  title: "",
  context: {},
  validation: true,
  ruleOrGroup: { combinator: "and", rules: [] },
  rules: [],
  path: [],
  level: 0,
  schema: undefined!,
  parentDisabled: false,
  shiftUpDisabled: false,
  shiftDownDisabled: false,
  testID: "",
  dispatchAction: vi.fn(),
};

const baseSelectorProps = {
  value: "event.chat.selected_model",
  handleOnChange: vi.fn(),
  options: [
    { name: "event.chat.selected_model", label: "event.chat.selected_model", value: "event.chat.selected_model" },
    { name: "event.stream.text_content", label: "event.stream.text_content", value: "event.stream.text_content" },
  ],
  disabled: false,
  className: "",
  title: "",
  multiple: false,
  listsAsArrays: false,
  field: "event.chat.selected_model",
  fieldData: { name: "event.chat.selected_model", label: "event.chat.selected_model" },
  operator: "=",
  rule: { field: "event.chat.selected_model", operator: "=", value: "" },
  ruleGroup: { combinator: "and", rules: [] },
  path: [],
  level: 0,
  context: {},
  validation: true,
  schema: undefined!,
  parentDisabled: false,
  testID: "",
};

describe("RqbActionButton", () => {
  it("renders label and calls handleOnClick when clicked", async () => {
    const handleOnClick = vi.fn();
    const user = userEvent.setup();

    render(<RqbActionButton {...baseActionProps} label="+ Rule" handleOnClick={handleOnClick} />);

    const button = screen.getByRole("button", { name: "+ Rule" });
    expect(button).toBeInTheDocument();

    await user.click(button);
    expect(handleOnClick).toHaveBeenCalledOnce();
  });

  it("is disabled when disabled prop is true", () => {
    render(<RqbActionButton {...baseActionProps} label="Add rule" disabled />);

    expect(screen.getByRole("button", { name: "Add rule" })).toBeDisabled();
  });
});

describe("RqbRemoveButton", () => {
  it("renders label and calls handleOnClick when clicked", async () => {
    const handleOnClick = vi.fn();
    const user = userEvent.setup();

    render(<RqbRemoveButton {...baseActionProps} label="x" handleOnClick={handleOnClick} />);

    const button = screen.getByRole("button", { name: "x" });
    expect(button).toBeInTheDocument();

    await user.click(button);
    expect(handleOnClick).toHaveBeenCalledOnce();
  });

  it("is disabled when disabled prop is true", () => {
    render(<RqbRemoveButton {...baseActionProps} label="x" disabled />);

    expect(screen.getByRole("button", { name: "x" })).toBeDisabled();
  });
});

describe("RqbSelector", () => {
  it("renders with current value selected", () => {
    render(<RqbSelector {...baseSelectorProps} />);

    expect(screen.getByRole("combobox")).toBeInTheDocument();
    expect(screen.getByText("event.chat.selected_model")).toBeInTheDocument();
  });

  it("is disabled when disabled prop is true", () => {
    render(<RqbSelector {...baseSelectorProps} disabled />);

    expect(screen.getByRole("combobox")).toBeDisabled();
  });

  it("renders grouped options when options contain nested options array", () => {
    const groupedOptions = [
      {
        label: "Chat",
        options: [
          { name: "event.chat.selected_model", label: "selected_model", value: "event.chat.selected_model" },
          { name: "event.chat.session_id", label: "session_id", value: "event.chat.session_id" },
        ],
      },
    ];

    render(<RqbSelector {...baseSelectorProps} value="event.chat.selected_model" options={groupedOptions} />);

    expect(screen.getByRole("combobox")).toBeInTheDocument();
  });
});

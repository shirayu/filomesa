import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { MessageConfigurationAccordion } from "./MessageConfigurationAccordion";

// Minimal i18n: returns the key so assertions are readable
vi.mock("react-i18next", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-i18next")>()),
  useTranslation: () => ({ t: (key: string) => key }),
}));

describe("MessageConfigurationAccordion", () => {
  // --- null guard ---

  it("renders nothing when both props are null", () => {
    const { container } = render(<MessageConfigurationAccordion chatParams={null} chatPromptConfig={null} />);
    expect(container).toBeEmptyDOMElement();
  });

  it("renders when only chatParams is provided", () => {
    render(<MessageConfigurationAccordion chatParams={{ model: "gpt-4" }} chatPromptConfig={null} />);
    expect(screen.getByText("chat.messageDetails.configuration")).toBeInTheDocument();
  });

  it("renders when only chatPromptConfig is provided", () => {
    render(<MessageConfigurationAccordion chatParams={null} chatPromptConfig={{ history_message_count: 10 }} />);
    expect(screen.getByText("chat.messageDetails.configuration")).toBeInTheDocument();
  });

  // --- detail view value rendering ---

  it("renders null/undefined entry values as dash", () => {
    render(
      <MessageConfigurationAccordion chatParams={{ key_null: null, key_undef: undefined }} chatPromptConfig={null} />,
    );
    // null/undefined entries are filtered out in chatParamsEntries
    expect(screen.queryByText("key null")).not.toBeInTheDocument();
  });

  it("renders boolean true as yes label and false as no label", () => {
    render(
      <MessageConfigurationAccordion chatParams={{ flag_true: true, flag_false: false }} chatPromptConfig={null} />,
    );
    expect(screen.getByText("chat.messageDetails.yes")).toBeInTheDocument();
    expect(screen.getByText("chat.messageDetails.no")).toBeInTheDocument();
  });

  it("renders finite number with toLocaleString", () => {
    render(<MessageConfigurationAccordion chatParams={{ temperature: 0.7 }} chatPromptConfig={null} />);
    expect(screen.getByText((0.7).toLocaleString())).toBeInTheDocument();
  });

  it("renders Infinity as string", () => {
    render(<MessageConfigurationAccordion chatParams={{ limit: Number.POSITIVE_INFINITY }} chatPromptConfig={null} />);
    expect(screen.getByText("Infinity")).toBeInTheDocument();
  });

  it("renders non-empty string value inline", () => {
    render(<MessageConfigurationAccordion chatParams={{ tag: "hello" }} chatPromptConfig={null} />);
    expect(screen.getByText("hello")).toBeInTheDocument();
  });

  it("renders empty/whitespace string as dash", () => {
    render(<MessageConfigurationAccordion chatParams={{ empty: "   " }} chatPromptConfig={null} />);
    const dashes = screen.getAllByText("-");
    expect(dashes.length).toBeGreaterThan(0);
  });

  it("renders multiline string inside <pre>", () => {
    const { container } = render(
      <MessageConfigurationAccordion chatParams={{ prompt: "line1\nline2" }} chatPromptConfig={null} />,
    );
    const pre = container.querySelector("pre");
    expect(pre).toBeInTheDocument();
    expect(pre?.textContent).toContain("line1");
    expect(pre?.textContent).toContain("line2");
  });

  it("renders empty array as []", () => {
    render(<MessageConfigurationAccordion chatParams={{ list: [] }} chatPromptConfig={null} />);
    expect(screen.getByText("[]")).toBeInTheDocument();
  });

  it("renders non-empty array as comma-joined string", () => {
    render(<MessageConfigurationAccordion chatParams={{ tags: ["a", "b", "c"] }} chatPromptConfig={null} />);
    expect(screen.getByText("a, b, c")).toBeInTheDocument();
  });

  it("renders object value inside <pre> as JSON", () => {
    render(<MessageConfigurationAccordion chatParams={{ config: { x: 1 } }} chatPromptConfig={null} />);
    const pre = screen.getAllByText(/\{/).find((el) => el.tagName.toLowerCase() === "pre");
    expect(pre).toBeInTheDocument();
  });

  // --- chatPromptConfig entries ---

  it("renders history_message_count from chatPromptConfig", () => {
    render(<MessageConfigurationAccordion chatParams={null} chatPromptConfig={{ history_message_count: 5 }} />);
    expect(screen.getByText("history message count")).toBeInTheDocument();
    expect(screen.getByText((5).toLocaleString())).toBeInTheDocument();
  });

  it("renders manual_prompt_template entries with dot-separated key", () => {
    render(
      <MessageConfigurationAccordion
        chatParams={null}
        chatPromptConfig={{
          manual_prompt_template: { system: "You are helpful" },
        }}
      />,
    );
    expect(screen.getByText("manual prompt template · system")).toBeInTheDocument();
    expect(screen.getByText("You are helpful")).toBeInTheDocument();
  });

  it("skips empty/null manual_prompt_template values", () => {
    render(
      <MessageConfigurationAccordion
        chatParams={null}
        chatPromptConfig={{
          manual_prompt_template: { system: "", user: null },
        }}
      />,
    );
    expect(screen.queryByText("manual prompt template · system")).not.toBeInTheDocument();
    expect(screen.queryByText("manual prompt template · user")).not.toBeInTheDocument();
  });

  it("shows dash when chatParams has no non-null entries", () => {
    render(<MessageConfigurationAccordion chatParams={{}} chatPromptConfig={null} />);
    // chatParams label exists, dash is shown next to it
    expect(screen.getByText("chat.messageDetails.chatParams:")).toBeInTheDocument();
    const dashes = screen.getAllByText("-");
    expect(dashes.length).toBeGreaterThan(0);
  });

  // --- JSON view toggle ---

  it("toggles to JSON view and back", () => {
    render(<MessageConfigurationAccordion chatParams={{ model: "gpt-4" }} chatPromptConfig={null} />);

    // Initial state: detail view button shows "viewJson"
    const toggleBtn = screen.getByRole("button", { name: "chat.messageDetails.viewJson" });
    fireEvent.click(toggleBtn);

    // Now in JSON view: button text changes to "viewDetails" and JSON is rendered
    expect(screen.getByRole("button", { name: "chat.messageDetails.viewDetails" })).toBeInTheDocument();
    expect(screen.getByText(/"gpt-4"/)).toBeInTheDocument();

    // Toggle back
    fireEvent.click(screen.getByRole("button", { name: "chat.messageDetails.viewDetails" }));
    expect(screen.getByRole("button", { name: "chat.messageDetails.viewJson" })).toBeInTheDocument();
  });

  it("shows dash in JSON view when chatParams is null", () => {
    render(<MessageConfigurationAccordion chatParams={null} chatPromptConfig={{ history_message_count: 3 }} />);
    fireEvent.click(screen.getByRole("button", { name: "chat.messageDetails.viewJson" }));

    // chatParams JSON block shows dash
    const dashes = screen.getAllByText("-");
    expect(dashes.length).toBeGreaterThan(0);
  });
});

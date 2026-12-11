import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { buildWorkflowId } from "@/test/utils/semantic-type-builders";
import type { WorkflowDefinition } from "../../automation/types";
import { WorkflowComposerChips } from "./WorkflowComposerChips";

vi.mock("react-i18next", () => ({
  useTranslation: () => ({ t: (key: string) => key }),
}));

const workflow: WorkflowDefinition = {
  schema_version: 4,
  id: buildWorkflowId("workflow.composer.inputs"),
  name: "Translator",
  enabled: true,
  events: [],
  inputs: {
    target: {
      type: "select",
      label: "Target language",
      default: "ja",
      options: [
        { value: "ja", label: "Japanese" },
        { value: "en", label: "English" },
      ],
    },
    glossary: { type: "textarea", label: "Glossary", default: "", max_length: 120 },
  },
};

describe("WorkflowComposerChips", () => {
  it("shows input workflows without pinning and edits their session values", async () => {
    const onSetInput = vi.fn();
    const onReset = vi.fn();
    render(
      <WorkflowComposerChips
        workflows={[workflow]}
        selectedModel={null}
        overrides={{ [workflow.id]: { enabled: false } }}
        onSetEnabled={vi.fn()}
        onSetInput={onSetInput}
        onReset={onReset}
      />,
    );

    fireEvent.click(screen.getByRole("button", { name: /Translator/ }));
    fireEvent.click(await screen.findByLabelText("Target language"));
    fireEvent.click(await screen.findByRole("option", { name: "English" }));
    fireEvent.change(screen.getByLabelText("Glossary"), { target: { value: "cat => neko" } });
    expect(onSetInput).toHaveBeenNthCalledWith(1, workflow.id, "target", "en");
    expect(onSetInput).toHaveBeenNthCalledWith(2, workflow.id, "glossary", "cat => neko");

    fireEvent.click(screen.getByRole("button", { name: "chat.workflowComposer.reset" }));
    expect(onReset).toHaveBeenCalledWith(workflow.id);
  });

  it("edits declared structured row cells as JSON values", async () => {
    const onSetInput = vi.fn();
    const rowWorkflow: WorkflowDefinition = {
      ...workflow,
      inputs: {
        glossary: {
          type: "rows",
          label: "Glossary",
          columns: [
            { name: "source", label: "Source", required: true },
            { name: "target", label: "Target", required: true },
          ],
          default: [],
        },
      },
    };
    render(
      <WorkflowComposerChips
        workflows={[rowWorkflow]}
        selectedModel={null}
        overrides={{ [rowWorkflow.id]: { inputs: { glossary: [{ source: "cat", target: "neko" }] } } }}
        onSetEnabled={vi.fn()}
        onSetInput={onSetInput}
        onReset={vi.fn()}
      />,
    );

    fireEvent.click(screen.getByRole("button", { name: /Translator/ }));
    fireEvent.change(await screen.findByLabelText(/Source/), { target: { value: "dog" } });
    fireEvent.click(screen.getByRole("button", { name: "chat.workflowComposer.confirmRows" }));

    expect(onSetInput).toHaveBeenCalledWith(rowWorkflow.id, "glossary", [{ source: "dog", target: "neko" }]);
  });

  it("hides model-conditioned workflows when no model is selected", () => {
    render(
      <WorkflowComposerChips
        workflows={[{ ...workflow, composer_visibility: { model_id_contains: ["model-a"] } }]}
        selectedModel={null}
        overrides={{}}
        onSetEnabled={vi.fn()}
        onSetInput={vi.fn()}
        onReset={vi.fn()}
      />,
    );
    expect(screen.queryByRole("button", { name: /Translator/ })).not.toBeInTheDocument();
  });

  it("toggles current-chat activation from a sibling accessible control", () => {
    const onSetEnabled = vi.fn();
    render(
      <WorkflowComposerChips
        workflows={[workflow]}
        selectedModel={null}
        overrides={{ [workflow.id]: { enabled: false } }}
        onSetEnabled={onSetEnabled}
        onSetInput={vi.fn()}
        onReset={vi.fn()}
      />,
    );
    const toggle = screen.getByRole("switch", { name: "chat.workflowComposer.toggle" });
    expect(toggle).toHaveAttribute("aria-checked", "false");
    fireEvent.click(toggle);
    expect(onSetEnabled).toHaveBeenCalledWith(workflow.id, true);
    expect(screen.queryByRole("checkbox")).not.toBeInTheDocument();
  });

  it("keeps an enabled workflow discoverable when its current-chat override is off", () => {
    render(
      <WorkflowComposerChips
        workflows={[{ ...workflow, enabled: false, persistedEnabled: true }]}
        selectedModel={null}
        overrides={{ [workflow.id]: { enabled: false } }}
        onSetEnabled={vi.fn()}
        onSetInput={vi.fn()}
        onReset={vi.fn()}
      />,
    );
    expect(screen.getByRole("switch", { name: "chat.workflowComposer.toggle" })).toHaveAttribute(
      "aria-checked",
      "false",
    );
  });
});

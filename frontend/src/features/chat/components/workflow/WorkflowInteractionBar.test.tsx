import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ComponentProps } from "react";
import { describe, expect, it, vi } from "vitest";
import { buildWorkflowId } from "@/test/utils/semantic-type-builders";
import { trustedWorkflowInteractionId } from "@/types/semantic-types.gen";
import { WorkflowInteractionBar } from "./WorkflowInteractionBar";

const createProps = (): ComponentProps<typeof WorkflowInteractionBar> => ({
  interactions: [
    {
      workflow_id: buildWorkflowId("wf-1"),
      interactions: [
        {
          interaction_id: trustedWorkflowInteractionId("notice-1"),
          interaction_kind: "display",
          component: "notice",
          label: "Display fallback",
          title: "Notice title",
          description: "Notice body",
        },
        {
          interaction_id: trustedWorkflowInteractionId("action-1"),
          interaction_kind: "action",
          component: "button",
          label: "Run action",
        },
      ],
    },
    {
      workflow_id: buildWorkflowId("wf-2"),
      interactions: [
        {
          interaction_id: trustedWorkflowInteractionId("action-2"),
          interaction_kind: "action",
          component: "button",
          label: "Second action",
          disabled: true,
        },
      ],
    },
  ],
  onAction: vi.fn(),
});

describe("WorkflowInteractionBar", () => {
  it("renders notices and buttons in workflow and interaction order", () => {
    render(<WorkflowInteractionBar {...createProps()} />);

    expect(screen.getByText("Notice title")).toBeInTheDocument();
    expect(screen.getByText("Notice body")).toBeInTheDocument();

    const buttons = screen.getAllByRole("button");
    expect(buttons).toHaveLength(2);
    expect(buttons[0]).toHaveTextContent("Run action");
    expect(buttons[1]).toHaveTextContent("Second action");
    expect(buttons[1]).toBeDisabled();
  });

  it("emits action_clicked with workflow and interaction metadata", async () => {
    const user = userEvent.setup();
    const props = createProps();

    render(<WorkflowInteractionBar {...props} />);
    await user.click(screen.getByRole("button", { name: "Run action" }));

    expect(props.onAction).toHaveBeenCalledWith(
      buildWorkflowId("wf-1"),
      expect.objectContaining({
        interaction_id: "action-1",
      }),
      "action_clicked",
    );
  });

  it("does not emit action when the bar is disabled", async () => {
    const user = userEvent.setup();
    const props = createProps();

    render(<WorkflowInteractionBar {...props} disabled />);
    const button = screen.getByRole("button", { name: "Run action" });

    expect(button).toBeDisabled();
    await user.click(button);

    expect(props.onAction).not.toHaveBeenCalled();
  });

  it("renders confirmation button with destructive variant and description", async () => {
    const user = userEvent.setup();
    const onAction = vi.fn();

    render(
      <WorkflowInteractionBar
        interactions={[
          {
            workflow_id: buildWorkflowId("wf-1"),
            interactions: [
              {
                interaction_id: trustedWorkflowInteractionId("confirm-delete"),
                interaction_kind: "confirmation",
                component: "button",
                label: "Delete chat",
                variant: "destructive",
                description: "This action cannot be undone.",
              },
            ],
          },
        ]}
        onAction={onAction}
      />,
    );

    expect(screen.getByText("This action cannot be undone.")).toBeInTheDocument();
    const button = screen.getByRole("button", { name: "Delete chat" });
    expect(button).toBeInTheDocument();

    await user.click(button);
    expect(onAction).toHaveBeenCalledWith(
      buildWorkflowId("wf-1"),
      expect.objectContaining({ interaction_id: "confirm-delete" }),
      "action_clicked",
    );
  });

  it("renders selection/button_group with options and emits value on click", async () => {
    const user = userEvent.setup();
    const onAction = vi.fn();

    render(
      <WorkflowInteractionBar
        interactions={[
          {
            workflow_id: buildWorkflowId("wf-1"),
            interactions: [
              {
                interaction_id: trustedWorkflowInteractionId("language-picker"),
                interaction_kind: "selection",
                component: "button_group",
                label: "Choose language",
                options: [
                  { label: "Japanese", value: "ja" },
                  { label: "English", value: "en" },
                ],
              },
            ],
          },
        ]}
        onAction={onAction}
      />,
    );

    expect(screen.getByText("Choose language")).toBeInTheDocument();
    const buttons = screen.getAllByRole("button");
    expect(buttons).toHaveLength(2);
    expect(buttons[0]).toHaveTextContent("Japanese");
    expect(buttons[1]).toHaveTextContent("English");
    expect(buttons[0]).toHaveClass("whitespace-normal");
    expect(buttons[0]).toHaveClass("h-auto");
    expect(buttons[0]).toHaveClass("border");

    await user.click(buttons[0]);
    expect(onAction).toHaveBeenCalledWith(
      buildWorkflowId("wf-1"),
      expect.objectContaining({ interaction_id: "language-picker" }),
      "action_clicked",
      "ja",
    );
  });

  it("renders input/text_input and emits value on submit button click", async () => {
    const user = userEvent.setup();
    const onAction = vi.fn();

    render(
      <WorkflowInteractionBar
        interactions={[
          {
            workflow_id: buildWorkflowId("wf-1"),
            interactions: [
              {
                interaction_id: trustedWorkflowInteractionId("persona-input"),
                interaction_kind: "input",
                component: "text_input",
                label: "Enter persona name",
                placeholder: "e.g. Socrates",
              },
            ],
          },
        ]}
        onAction={onAction}
      />,
    );

    expect(screen.getByText("Enter persona name")).toBeInTheDocument();
    const input = screen.getByPlaceholderText("e.g. Socrates");
    await user.type(input, "Aristotle");

    const submitButton = screen.getByRole("button", { name: "Send" });
    await user.click(submitButton);

    expect(onAction).toHaveBeenCalledWith(
      buildWorkflowId("wf-1"),
      expect.objectContaining({ interaction_id: "persona-input" }),
      "action_clicked",
      "Aristotle",
    );
  });

  it("submits input/text_input on Enter key", async () => {
    const user = userEvent.setup();
    const onAction = vi.fn();

    render(
      <WorkflowInteractionBar
        interactions={[
          {
            workflow_id: buildWorkflowId("wf-1"),
            interactions: [
              {
                interaction_id: trustedWorkflowInteractionId("text-1"),
                interaction_kind: "input",
                component: "text_input",
                label: "Type something",
                placeholder: "Enter text",
              },
            ],
          },
        ]}
        onAction={onAction}
      />,
    );

    const input = screen.getByPlaceholderText("Enter text");
    await user.type(input, "Hello{Enter}");

    expect(onAction).toHaveBeenCalledWith(
      buildWorkflowId("wf-1"),
      expect.objectContaining({ interaction_id: "text-1" }),
      "action_clicked",
      "Hello",
    );
  });

  it("returns null when there are no renderable interactions", () => {
    const { container } = render(
      <WorkflowInteractionBar
        interactions={[
          {
            workflow_id: buildWorkflowId("wf-1"),
            interactions: [
              {
                interaction_id: trustedWorkflowInteractionId("unsupported"),
                interaction_kind: "action",
                component: "notice",
                label: "Unsupported",
              },
            ],
          },
        ]}
        onAction={vi.fn()}
      />,
    );

    expect(container).toBeEmptyDOMElement();
  });
});

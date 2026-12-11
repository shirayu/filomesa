import { useState } from "react";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { cn } from "@/lib/utils";
import type { WorkflowId } from "@/types/semantic-types.gen";
import {
  INTERACTION_COMPONENT,
  INTERACTION_KIND,
  WORKFLOW_UI_ACTION_EVENT_KIND,
  type WorkflowUiActionEventKind,
} from "@/types/workflow/contracts.gen";
import type { WorkflowInteractionState } from "../../automation/runtime";
import type { InteractionDefinition } from "../../automation/types";

interface WorkflowInteractionBarProps {
  interactions: WorkflowInteractionState[];
  onAction: (
    workflowId: WorkflowId,
    interaction: InteractionDefinition,
    eventKind: WorkflowUiActionEventKind,
    value?: string,
  ) => void;
  disabled?: boolean;
}

type OnAction = WorkflowInteractionBarProps["onAction"];

const renderActionButton = (
  workflowId: WorkflowId,
  interaction: InteractionDefinition,
  disabled: boolean,
  onAction: OnAction,
) => (
  <Button
    key={`${workflowId}:${interaction.interaction_id}`}
    type="button"
    variant={interaction.variant === "secondary" ? "secondary" : "default"}
    disabled={disabled || interaction.disabled}
    onClick={() => onAction(workflowId, interaction, WORKFLOW_UI_ACTION_EVENT_KIND.ACTION_CLICKED)}
  >
    {interaction.label}
  </Button>
);

const renderConfirmationButton = (
  workflowId: WorkflowId,
  interaction: InteractionDefinition,
  disabled: boolean,
  onAction: OnAction,
) => (
  <div key={`${workflowId}:${interaction.interaction_id}`} className="flex flex-col gap-1">
    {interaction.description ? <p className="text-xs text-muted-foreground">{interaction.description}</p> : null}
    <Button
      type="button"
      variant={interaction.variant === "destructive" ? "destructive" : "default"}
      disabled={disabled || interaction.disabled}
      onClick={() => onAction(workflowId, interaction, WORKFLOW_UI_ACTION_EVENT_KIND.ACTION_CLICKED)}
    >
      {interaction.label}
    </Button>
  </div>
);

const renderNotice = (workflowId: WorkflowId, interaction: InteractionDefinition) => (
  <Alert key={`${workflowId}:${interaction.interaction_id}`} className="py-3">
    {interaction.title ? <AlertTitle>{interaction.title}</AlertTitle> : null}
    <AlertDescription>{interaction.description ?? interaction.label}</AlertDescription>
  </Alert>
);

const SelectionButtonGroup = ({
  workflowId,
  interaction,
  disabled,
  onAction,
}: {
  workflowId: WorkflowId;
  interaction: InteractionDefinition;
  disabled: boolean;
  onAction: OnAction;
}) => (
  <div key={`${workflowId}:${interaction.interaction_id}`} className="flex flex-col gap-1">
    {interaction.label ? <p className="text-xs text-muted-foreground">{interaction.label}</p> : null}
    <div className="flex flex-wrap gap-2">
      {(interaction.options ?? [])
        .filter((o) => o.label.trim().length > 0)
        .map((option) => (
          <Button
            key={option.value}
            type="button"
            variant="outline"
            className="h-auto min-h-9 max-w-full whitespace-normal text-left leading-snug"
            disabled={disabled || interaction.disabled}
            onClick={() =>
              onAction(workflowId, interaction, WORKFLOW_UI_ACTION_EVENT_KIND.ACTION_CLICKED, option.value)
            }
          >
            {option.label}
          </Button>
        ))}
    </div>
  </div>
);

const TextInputWidget = ({
  workflowId,
  interaction,
  disabled,
  onAction,
}: {
  workflowId: WorkflowId;
  interaction: InteractionDefinition;
  disabled: boolean;
  onAction: OnAction;
}) => {
  const [value, setValue] = useState("");

  const submit = () => {
    const trimmed = value.trim();
    if (!trimmed) return;
    onAction(workflowId, interaction, WORKFLOW_UI_ACTION_EVENT_KIND.ACTION_CLICKED, trimmed);
    setValue("");
  };

  return (
    <div key={`${workflowId}:${interaction.interaction_id}`} className="flex flex-col gap-1">
      {interaction.label ? <p className="text-xs text-muted-foreground">{interaction.label}</p> : null}
      <div className="flex gap-2">
        <Input
          className="h-8 text-sm"
          placeholder={interaction.placeholder ?? ""}
          value={value}
          disabled={disabled || interaction.disabled}
          onChange={(e) => setValue(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey) {
              e.preventDefault();
              submit();
            }
          }}
        />
        <Button
          type="button"
          size="sm"
          disabled={disabled || interaction.disabled || value.trim().length === 0}
          onClick={submit}
        >
          Send
        </Button>
      </div>
    </div>
  );
};

const renderInteraction = (
  workflowId: WorkflowId,
  interaction: InteractionDefinition,
  disabled: boolean,
  onAction: OnAction,
) => {
  if (
    interaction.interaction_kind === INTERACTION_KIND.ACTION &&
    interaction.component === INTERACTION_COMPONENT.BUTTON
  ) {
    return renderActionButton(workflowId, interaction, disabled, onAction);
  }
  if (
    interaction.interaction_kind === INTERACTION_KIND.CONFIRMATION &&
    interaction.component === INTERACTION_COMPONENT.BUTTON
  ) {
    return renderConfirmationButton(workflowId, interaction, disabled, onAction);
  }
  if (
    interaction.interaction_kind === INTERACTION_KIND.DISPLAY &&
    interaction.component === INTERACTION_COMPONENT.NOTICE
  ) {
    return renderNotice(workflowId, interaction);
  }
  if (
    interaction.interaction_kind === INTERACTION_KIND.SELECTION &&
    interaction.component === INTERACTION_COMPONENT.BUTTON_GROUP
  ) {
    return (
      <SelectionButtonGroup
        key={`${workflowId}:${interaction.interaction_id}`}
        workflowId={workflowId}
        interaction={interaction}
        disabled={disabled}
        onAction={onAction}
      />
    );
  }
  if (
    interaction.interaction_kind === INTERACTION_KIND.INPUT &&
    interaction.component === INTERACTION_COMPONENT.TEXT_INPUT
  ) {
    return (
      <TextInputWidget
        key={`${workflowId}:${interaction.interaction_id}`}
        workflowId={workflowId}
        interaction={interaction}
        disabled={disabled}
        onAction={onAction}
      />
    );
  }
  return null;
};

export const WorkflowInteractionBar = ({ interactions, onAction, disabled = false }: WorkflowInteractionBarProps) => {
  const items = interactions.flatMap((workflow) =>
    workflow.interactions.map((interaction) =>
      renderInteraction(workflow.workflow_id, interaction, disabled, onAction),
    ),
  );

  if (items.every((item) => item === null)) {
    return null;
  }

  return (
    <div
      className={cn("border-t border-border/60 bg-muted/20 px-3 py-3", "flex flex-col gap-2")}
      data-testid="workflow-interaction-bar"
    >
      {items}
    </div>
  );
};

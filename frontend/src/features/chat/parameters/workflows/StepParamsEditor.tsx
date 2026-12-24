import { useTranslation } from "react-i18next";
import { JsonEditor } from "@/components/ui/json-editor";
import { WORKFLOW_STEP_TYPE } from "@/types/workflow/contracts.gen";
import { AppendRequestMessageForm } from "./AppendRequestMessageForm";
import { ControlPauseGenerationForm } from "./ControlPauseGenerationForm";
import { ControlResumeGenerationForm } from "./ControlResumeGenerationForm";
import { ControlStopWorkflowForm } from "./ControlStopWorkflowForm";
import { ExtractJsonPathForm } from "./ExtractJsonPathForm";
import { GuardCooldownForm } from "./GuardCooldownForm";
import { GuardMaxRunsForm } from "./GuardMaxRunsForm";
import { NotifyUserForm } from "./NotifyUserForm";
import { RunLlmTaskForm } from "./RunLlmTaskForm";
import { SetChatParamsForm } from "./SetChatParamsForm";
import { SetChatPromptConfigForm } from "./SetChatPromptConfigForm";
import { SetRequestContextForm } from "./SetRequestContextForm";
import { SetSystemForm } from "./SetSystemForm";
import { SetVarForm } from "./SetVarForm";
import { ShowInteractionForm } from "./ShowInteractionForm";
import { TransformTextForm } from "./TransformTextForm";
import { TransformTextListForm } from "./TransformTextListForm";

interface StepParamsEditorProps {
  type: string;
  paramsJson: string;
  onChange: (paramsJson: string) => void;
  workflowStepTypes?: readonly string[];
}

export const StepParamsEditor = ({ type, paramsJson, onChange, workflowStepTypes }: StepParamsEditorProps) => {
  const { t } = useTranslation();
  switch (type) {
    case WORKFLOW_STEP_TYPE.SET_CHAT_PARAMS:
      return <SetChatParamsForm paramsJson={paramsJson} onChange={onChange} />;
    case WORKFLOW_STEP_TYPE.SET_CHAT_PROMPT_CONFIG:
      return <SetChatPromptConfigForm paramsJson={paramsJson} onChange={onChange} />;
    case WORKFLOW_STEP_TYPE.SET_SYSTEM:
      return <SetSystemForm paramsJson={paramsJson} onChange={onChange} />;
    case WORKFLOW_STEP_TYPE.SET_VAR:
      return <SetVarForm paramsJson={paramsJson} onChange={onChange} />;
    case WORKFLOW_STEP_TYPE.APPEND_REQUEST_MESSAGE:
      return <AppendRequestMessageForm paramsJson={paramsJson} onChange={onChange} />;
    case WORKFLOW_STEP_TYPE.CONTROL_STOP_WORKFLOW:
      return <ControlStopWorkflowForm />;
    case WORKFLOW_STEP_TYPE.GUARD_MAX_RUNS:
      return <GuardMaxRunsForm paramsJson={paramsJson} onChange={onChange} />;
    case WORKFLOW_STEP_TYPE.CONTROL_PAUSE_GENERATION:
      return <ControlPauseGenerationForm workflowStepTypes={workflowStepTypes} />;
    case WORKFLOW_STEP_TYPE.CONTROL_RESUME_GENERATION:
      return <ControlResumeGenerationForm />;
    case WORKFLOW_STEP_TYPE.RUN_LLM_TASK:
      return <RunLlmTaskForm paramsJson={paramsJson} onChange={onChange} />;
    case WORKFLOW_STEP_TYPE.TRANSFORM_TEXT:
      return <TransformTextForm paramsJson={paramsJson} onChange={onChange} />;
    case WORKFLOW_STEP_TYPE.TRANSFORM_TEXT_LIST:
      return <TransformTextListForm paramsJson={paramsJson} onChange={onChange} />;
    case WORKFLOW_STEP_TYPE.SET_REQUEST_CONTEXT:
      return <SetRequestContextForm paramsJson={paramsJson} onChange={onChange} />;
    case WORKFLOW_STEP_TYPE.UI_SHOW_INTERACTION:
      return <ShowInteractionForm paramsJson={paramsJson} onChange={onChange} />;
    case WORKFLOW_STEP_TYPE.EXTRACT_JSON_PATH:
      return <ExtractJsonPathForm paramsJson={paramsJson} onChange={onChange} />;
    case WORKFLOW_STEP_TYPE.GUARD_COOLDOWN:
      return <GuardCooldownForm paramsJson={paramsJson} onChange={onChange} />;
    case WORKFLOW_STEP_TYPE.NOTIFY_USER:
      return <NotifyUserForm paramsJson={paramsJson} onChange={onChange} />;
    default:
      return (
        <JsonEditor
          value={paramsJson}
          placeholder="{}"
          onChange={onChange}
          ariaLabel={t("chat.parameters.workflows.dialog.stepParams")}
        />
      );
  }
};

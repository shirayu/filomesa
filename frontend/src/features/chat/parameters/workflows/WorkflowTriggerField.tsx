import { useTranslation } from "react-i18next";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { WORKFLOW_TRIGGER_TYPE, WORKFLOW_TRIGGER_TYPES } from "@/types/workflow/contracts.gen";
import { SUPPORTED_TRIGGER_TYPES } from "../../automation/types";

const KNOWN_TRIGGER_SET = new Set<string>(WORKFLOW_TRIGGER_TYPES);
const IMPLEMENTED_TRIGGER_SET = new Set<string>(SUPPORTED_TRIGGER_TYPES);

const triggerLabel = (trigger: string, t: (key: string) => string): string => {
  switch (trigger) {
    case WORKFLOW_TRIGGER_TYPE.CHAT_BEFORE_STREAM_START:
      return t("chat.parameters.workflows.dialog.triggerBeforeStreamStart");
    case WORKFLOW_TRIGGER_TYPE.CHAT_USER_MESSAGE_SUBMITTED:
      return t("chat.parameters.workflows.dialog.triggerUserMessageSubmitted");
    case WORKFLOW_TRIGGER_TYPE.CHAT_STREAM_CHUNK_RECEIVED:
      return t("chat.parameters.workflows.dialog.triggerStreamChunkReceived");
    case WORKFLOW_TRIGGER_TYPE.CHAT_STREAM_FINISHED:
      return t("chat.parameters.workflows.dialog.triggerStreamFinished");
    case WORKFLOW_TRIGGER_TYPE.CHAT_SESSION_OPENED:
      return t("chat.parameters.workflows.dialog.triggerSessionOpened");
    case WORKFLOW_TRIGGER_TYPE.CHAT_WORKFLOW_UI_ACTION:
      return t("chat.parameters.workflows.dialog.triggerWorkflowUiAction");
    default:
      return trigger;
  }
};

const triggerOptionLabel = (trigger: string, t: (key: string) => string): string => {
  const base = `${triggerLabel(trigger, t)} (${trigger})`;
  return IMPLEMENTED_TRIGGER_SET.has(trigger)
    ? base
    : `${base} (${t("chat.parameters.workflows.dialog.triggerNotImplemented")})`;
};

interface WorkflowTriggerFieldProps {
  trigger: string;
  showStreamGuardHint?: boolean;
  onChange: (trigger: string) => void;
}

export const WorkflowTriggerField = ({ trigger, showStreamGuardHint = false, onChange }: WorkflowTriggerFieldProps) => {
  const { t } = useTranslation();

  return (
    <div className="space-y-2">
      <div className="flex items-start gap-3">
        <Label className="text-xs w-20 shrink-0">{t("chat.parameters.workflows.dialog.triggerLabel")}</Label>
        <div className="flex-1 min-w-0">
          <Select value={trigger} onValueChange={onChange}>
            <SelectTrigger className="h-8 text-xs w-full">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              {WORKFLOW_TRIGGER_TYPES.map((candidateTrigger) => (
                <SelectItem
                  key={candidateTrigger}
                  value={candidateTrigger}
                  className="text-xs"
                  disabled={!IMPLEMENTED_TRIGGER_SET.has(candidateTrigger)}
                >
                  {triggerOptionLabel(candidateTrigger, t)}
                </SelectItem>
              ))}
              {!KNOWN_TRIGGER_SET.has(trigger) && (
                <SelectItem value={trigger} className="text-xs">
                  {t("chat.parameters.workflows.dialog.triggerUnknown", { trigger })}
                </SelectItem>
              )}
            </SelectContent>
          </Select>
        </div>
      </div>
      {showStreamGuardHint && (
        <Alert className="py-2">
          <AlertDescription className="text-xs">
            {t("chat.parameters.workflows.dialog.streamChunkGuardBanner")}
          </AlertDescription>
        </Alert>
      )}
    </div>
  );
};

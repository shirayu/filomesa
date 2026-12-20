import type { TFunction } from "i18next";
import { type ComponentProps, lazy, type ReactNode, type Ref, Suspense } from "react";
import { getAttachMaxReachedTitle } from "@/features/chat/attachments/attachMaxReachedTitle";
import type { MediaSelectionReason } from "@/features/chat/attachments/mediaSelection";
import { ChatActions } from "@/features/chat/components/ChatActions";
import { ChatInput } from "@/features/chat/components/ChatInput";
import type { ComposerAttachmentPreviewsProps } from "@/features/chat/components/ComposerAttachmentPreviews";
import { ComposerDropStatus, type ComposerDropStatusProps } from "@/features/chat/components/ComposerDropStatus";
import { PinnedParameterQuickControls } from "@/features/chat/components/PinnedParameterQuickControls";
import {
  TempChatExpiredWarning,
  type TempChatExpiredWarningProps,
} from "@/features/chat/components/TempChatExpiredWarning";
import { WorkflowComposerChips } from "@/features/chat/components/workflow/WorkflowComposerChips";
import { ChatExportDropPrompt } from "@/features/chat/import-export/ChatExportDropPrompt";
import type { MediaResponseItem } from "@/types/api/types.gen";
import type { MediaAssetId } from "@/types/semantic-types.gen";
import type { ChatComposerProps } from "./ChatComposer.types";

const MediaLibraryPicker = lazy(() =>
  import("@/features/chat/components/MediaLibraryPicker").then((module) => ({ default: module.MediaLibraryPicker })),
);
const ComposerAttachmentPreviews = lazy(() =>
  import("@/features/chat/components/ComposerAttachmentPreviews").then((module) => ({
    default: module.ComposerAttachmentPreviews,
  })),
);

type ChatComposerFooterProps = {
  textareaRef?: Ref<HTMLTextAreaElement>;
  workflow: ChatComposerFooterWorkflow;
  slots: ChatComposerFooterSlots;
};

type ChatComposerFooterSlots = {
  attachments: {
    dropStatus?: ComposerDropStatusProps;
    previews: ComposerAttachmentPreviewsProps;
    temporaryWarning: { visible: boolean; warning: TempChatExpiredWarningProps };
  };
  input: ComponentProps<typeof ChatInput>;
  validationMessage?: string;
  /** Decision form; when present it replaces the chat input and every chat-only control. */
  decisionPanel?: ReactNode;
  mediaLibrary: {
    open: boolean;
    onOpenChange: (open: boolean) => void;
    selectedAssetIds: ReadonlySet<MediaAssetId>;
    onSelect: (item: MediaResponseItem) => void;
    getItemDisabledReason?: (item: MediaResponseItem) => MediaSelectionReason | null;
  };
  exportPrompt: ComponentProps<typeof ChatExportDropPrompt>;
};

type ChatComposerFooterWorkflow = {
  authoring: ChatComposerProps["authoring"];
  commands: ChatComposerProps["commands"];
  transfer: ChatComposerProps["transfer"];
  contextUsage: ChatComposerProps["conversation"]["contextUsage"];
  hasMessages: boolean;
  t: TFunction;
  isSendDisabled: boolean;
  sendDisabledTitle?: string;
  isAttachButtonDisabled: boolean;
  isSettingLoading: boolean;
  onFilesSelected: (files: FileList) => void;
  onOpenMediaLibrary: () => void;
};

const PreparationStatus = ({ isPreparing, t }: { isPreparing?: boolean; t: TFunction }) =>
  isPreparing ? (
    <div role="status" aria-live="polite" className="px-1 text-sm text-muted-foreground">
      {t("chat.actions.preparingSend")}
    </div>
  ) : null;

type ChatComposerBodyProps = Pick<ChatComposerFooterProps, "textareaRef" | "workflow" | "slots">;

const ChatComposerDecisionBody = ({ slots }: ChatComposerBodyProps) => <>{slots.decisionPanel}</>;

const ChatComposerChatBody = ({ textareaRef, workflow, slots }: ChatComposerBodyProps) => (
  <>
    {workflow.authoring.workflowControls ? <WorkflowComposerChips {...workflow.authoring.workflowControls} /> : null}
    {workflow.authoring.generationParameters && workflow.authoring.pinnedParameterKeys ? (
      <PinnedParameterQuickControls
        pinnedKeys={workflow.authoring.pinnedParameterKeys}
        parameters={workflow.authoring.generationParameters.parameters}
        historyRangePinned={workflow.authoring.historyRangePinned ?? false}
        historyRange={{
          historyMessageCount: workflow.authoring.generationParameters.historyMessageCount,
          onHistoryMessageCountChange: workflow.authoring.generationParameters.setHistoryMessageCount,
        }}
        onSetCustomValue={workflow.authoring.generationParameters.setCustomValue}
        onResetToRecommended={workflow.authoring.generationParameters.resetToRecommended}
      />
    ) : null}
    <PreparationStatus isPreparing={workflow.authoring.isPreparing} t={workflow.t} />
    <ChatInput ref={textareaRef} {...slots.input} />
    {slots.validationMessage ? (
      <p role="alert" className="px-1 pt-1 text-sm text-destructive">
        {slots.validationMessage}
      </p>
    ) : null}
    <ChatActions
      send={{
        inputValue: slots.input.inputValue,
        isLoading: workflow.authoring.isLoading,
        isPreparing: workflow.authoring.isPreparing,
        isSendDisabled: workflow.isSendDisabled,
        sendDisabledTitle: workflow.sendDisabledTitle,
        onSendMessage: slots.input.onSendMessage,
        onStopMessage: workflow.commands.onStopMessage,
        onCancelSendPreparation: workflow.commands.onCancelSendPreparation,
      }}
      attach={{
        onFilesSelected: workflow.onFilesSelected,
        onOpenMediaLibrary: workflow.onOpenMediaLibrary,
        disabled: workflow.isAttachButtonDisabled,
        isSettingLoading: workflow.isSettingLoading,
        attachDisabledTitle: getAttachMaxReachedTitle({
          isAttachDisabled: workflow.isAttachButtonDisabled,
          imageAttachDisabled: Boolean(workflow.authoring.imageAttachDisabled),
          isSettingLoading: workflow.isSettingLoading,
          t: workflow.t,
        }),
      }}
      role={{
        selectedRole: workflow.authoring.selectedRole,
        onRoleChange: workflow.authoring.onRoleChange,
        isSystemRoleDisabled: workflow.hasMessages,
      }}
      transfer={{
        isLoading: workflow.authoring.isLoading,
        isImporting: workflow.transfer.isImporting,
        onImport: workflow.transfer.onImport,
      }}
      contextUsage={workflow.contextUsage}
      reasoning={{
        value: workflow.authoring.reasoningEffort ?? null,
        defaultValue: workflow.authoring.reasoningEffortDefault ?? null,
        support: workflow.authoring.reasoningSupport,
        reasoningEfforts: workflow.authoring.reasoningEfforts,
        selectedModel: workflow.authoring.selectedModel ?? null,
        onChange: workflow.authoring.onReasoningEffortChange ?? (() => undefined),
        onSetDefault: workflow.authoring.onReasoningEffortDefaultChange,
      }}
      generation={
        workflow.authoring.generationParameters
          ? {
              parameters: workflow.authoring.generationParameters.parameters,
              structuredOutput: workflow.authoring.structuredOutput,
              historyRange: {
                historyMessageCount: workflow.authoring.generationParameters.historyMessageCount,
                onHistoryMessageCountChange: workflow.authoring.generationParameters.setHistoryMessageCount,
              },
              onSetCustomValue: workflow.authoring.generationParameters.setCustomValue,
              onResetToRecommended: workflow.authoring.generationParameters.resetToRecommended,
              pinning: {
                historyRangePinned: workflow.authoring.historyRangePinned ?? false,
                pinnedKeys: new Set(workflow.authoring.pinnedParameterKeys ?? []),
                onTogglePin: workflow.authoring.onToggleParameterPin ?? (() => undefined),
                onToggleHistoryRangePin: workflow.authoring.onToggleHistoryRangePin,
                isPinSaving: workflow.authoring.isPinSaving ?? false,
              },
            }
          : undefined
      }
    />
  </>
);

export const ChatComposerFooter = ({ textareaRef, workflow, slots }: ChatComposerFooterProps) => (
  <>
    {slots.attachments.dropStatus && <ComposerDropStatus {...slots.attachments.dropStatus} />}
    <Suspense fallback={null}>
      <ComposerAttachmentPreviews {...slots.attachments.previews} />
    </Suspense>
    {slots.attachments.temporaryWarning.visible && (
      <TempChatExpiredWarning {...slots.attachments.temporaryWarning.warning} />
    )}
    <div className="flex min-w-0 flex-col gap-2 rounded-xl border border-input bg-background p-2 shadow-sm">
      {slots.decisionPanel ? (
        <ChatComposerDecisionBody workflow={workflow} slots={slots} />
      ) : (
        <ChatComposerChatBody textareaRef={textareaRef} workflow={workflow} slots={slots} />
      )}
    </div>
    <Suspense fallback={null}>{slots.mediaLibrary.open && <MediaLibraryPicker {...slots.mediaLibrary} />}</Suspense>
    <ChatExportDropPrompt {...slots.exportPrompt} />
  </>
);

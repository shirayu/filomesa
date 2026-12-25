import { NotebookPen } from "lucide-react";
import { useEffect, useRef } from "react";
import { TempChatSaveButton } from "@/components/layout/TempChatSaveButton";
import { ModelAnnotationPopover } from "@/components/ModelAnnotationPopover";
import { Button } from "@/components/ui/button";
import type { ChatComposerHandle } from "@/features/chat/components/ChatComposer";
import { CrossTabGenerationHintBadge } from "@/features/chat/components/CrossTabGenerationHintBadge";
import { useChatPageActions } from "@/features/chat/components/pageSections/ChatPageActions";
import { useChatComposerProps } from "@/features/chat/components/pageSections/props/useChatComposerProps";
import { useChatHeaderProps } from "@/features/chat/components/pageSections/props/useChatHeaderProps";
import { useChatMessageListProps } from "@/features/chat/components/pageSections/props/useChatMessageListProps";
import { useChatSidebarProps } from "@/features/chat/components/pageSections/props/useChatSidebarProps";
import { RemoteChangeIndicator } from "@/features/chat/components/RemoteChangeIndicator";
import { SaveStatusIndicator } from "@/features/chat/components/SaveStatusIndicator";
import { useChatDecisionAction } from "@/features/chat/decision/useChatDecisionAction";
import type { ChatModelChoice } from "@/features/chat/decision/useChatModelChoice";
import { ExportDropdown } from "@/features/chat/import-export/ExportDropdown";
import { SessionInfoButton } from "@/features/chat/sessions/SessionInfoButton";
import { useChatCrossTabGenerationHint } from "@/features/chat/sessions/useChatCrossTabGenerationHint";
import { modelDetailInfoFromChatModel } from "@/utils/modelDetailInfo";
import type { useChatPageHandlers } from "./useChatPageHandlers";
import type { useChatPageState } from "./useChatPageState";

type ChatPageState = ReturnType<typeof useChatPageState>;
type ChatPageHandlers = ReturnType<typeof useChatPageHandlers>;

const buildComposerNotice = ({
  isTempMode,
  pendingSnapshot,
  applyPendingRemoteChange,
}: Pick<ChatPageState["session"], "isTempMode" | "applyPendingRemoteChange"> & {
  pendingSnapshot: ChatPageState["meta"]["pendingRemotePresentation"]["pendingSnapshot"];
}) => {
  if (isTempMode) return null;
  return (
    <>
      {pendingSnapshot ? (
        <RemoteChangeIndicator
          key={[
            pendingSnapshot.sessionId,
            pendingSnapshot.identity.revision,
            pendingSnapshot.identity.settlementGeneration,
            pendingSnapshot.identity.selection.kind,
            pendingSnapshot.identity.selection.kind === "selected-leaf"
              ? pendingSnapshot.identity.selection.message_id
              : "none",
          ].join(":")}
          onApply={applyPendingRemoteChange}
          debugInfo={pendingSnapshot.debugInfo}
        />
      ) : null}
    </>
  );
};

export const useChatPageProps = (state: ChatPageState, handlers: ChatPageHandlers, choice: ChatModelChoice) => {
  const {
    models: { getModelPreference, modelLabelDefinitions, reloadModelLabelDefinitions },
    ui: { memoEditorOpen, setMemoEditorOpen },
    session: { isTempMode, currentSessionId, tempChatTitle, savingState, retryDirtySave, applyPendingRemoteChange },
    chat: {
      data: { allMessages, chatTree, activeMessageId },
    },
    io: {
      exportChat,
      exportFormat,
      exportScope,
      includeMedia,
      handleFormatChange,
      handleScopeChange,
      handleIncludeMediaChange,
      isExporting,
    },
    meta: { historyData, sessionMeta, pendingRemotePresentation },
    helpers: { t, handleSuccess, handleError },
    params: { fillComposerTextRef },
  } = state;

  const { handleSaveMemo } = handlers;

  const { exportChatHistory, copyMessageContent, copyBranchContent } = useChatPageActions({
    allMessages,
    chatTree,
    activeMessageId,
    exportChat,
    currentSessionId,
    tempChatTitle,
    sessionTitle: sessionMeta?.title,
    isTempMode,
    t,
    handleSuccess,
    handleError,
  });

  const selectedModel = choice.selectedModelId;
  const currentModel = choice.catalogModels.find((m) => m.id === selectedModel);
  const currentModelPreference = currentModel ? getModelPreference(currentModel.canonical_model_key) : null;

  const titleActions = (
    <>
      <TempChatSaveButton />
      {currentSessionId ? (
        <SessionInfoButton
          sessionId={currentSessionId}
          versions={{
            historyRevision: historyData?.runtime_history.revision,
            settlementGeneration: historyData?.runtime_history.settlement_generation,
            metadataRevision: sessionMeta?.revision,
          }}
          messages={allMessages}
        />
      ) : null}
      <ExportDropdown
        exportFormat={exportFormat}
        onFormatChange={handleFormatChange}
        exportScope={exportScope}
        onScopeChange={handleScopeChange}
        includeMedia={includeMedia}
        onIncludeMediaChange={handleIncludeMediaChange}
        onExport={() => void exportChatHistory()}
        disabled={allMessages.length === 0 || isExporting}
        isExporting={isExporting}
      />
    </>
  );

  const modelAnnotationTrigger = (
    <ModelAnnotationPopover
      open={memoEditorOpen}
      onOpenChange={setMemoEditorOpen}
      subject={{
        modelId: selectedModel ?? "",
        modelName: currentModel?.name || (selectedModel ?? ""),
        currentPreference: currentModelPreference,
        preferenceKey: currentModel?.canonical_model_key ?? null,
        labelDefinitions: modelLabelDefinitions,
        model: modelDetailInfoFromChatModel(currentModel),
      }}
      persistence={{
        onSave: (setting, preferenceKey) => handleSaveMemo(setting, preferenceKey ?? currentModel?.canonical_model_key),
        onReloadLabelDefinitions: reloadModelLabelDefinitions,
      }}
    >
      <Button variant="ghost" size="icon-sm" disabled={!selectedModel} title={t("models.annotation.button")}>
        <NotebookPen className="h-4 w-4" />
      </Button>
    </ModelAnnotationPopover>
  );

  const headerProps = useChatHeaderProps({
    state,
    handlers,
    choice,
    modelMemoTrigger: modelAnnotationTrigger,
    modelLabelDefinitions,
    copyBranchContent,
    titleActions,
  });

  const decision = useChatDecisionAction(state, choice);

  const messageListProps = useChatMessageListProps({
    state,
    handlers,
    copyMessageContent,
    decision,
  });

  const composerProps = useChatComposerProps({
    state,
    handlers,
    decision,
    choice,
  });

  const sidebarProps = useChatSidebarProps({ state });

  // Bridge between the page-level fillComposerTextRef and the ChatComposer imperative handle.
  const composerRef = useRef<ChatComposerHandle | null>(null);
  useEffect(() => {
    fillComposerTextRef.current = (text: string) => {
      composerRef.current?.fillText(text);
    };
    return () => {
      fillComposerTextRef.current = null;
    };
  }, [fillComposerTextRef]);

  const { isRemoteGenerationActive } = useChatCrossTabGenerationHint({ currentSessionId });

  const pendingSnapshot = pendingRemotePresentation.pendingSnapshot;
  const composerNotice = buildComposerNotice({
    isTempMode,
    pendingSnapshot,
    applyPendingRemoteChange,
  });

  const floatingElements = !isTempMode ? (
    <div className="absolute bottom-32 right-4 z-50 flex flex-col items-end gap-2">
      {isRemoteGenerationActive ? <CrossTabGenerationHintBadge /> : null}
      <SaveStatusIndicator status={savingState} onRetry={retryDirtySave} />
    </div>
  ) : null;

  return {
    headerProps,
    messageListProps,
    composerProps,
    composerRef,
    sidebarProps,
    composerNotice,
    floatingElements,
  };
};

import { Loader2, Pencil, Sparkles, Square } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { Button } from "@/components/ui/button";
import { DeleteTriggerButton } from "@/components/ui/delete-trigger-button";
import type { WorkflowDefinition } from "@/features/chat/automation/types";
import { AutoTitleProgress } from "@/features/chat/sessions/AutoTitleProgress";
import { DeleteSessionDialog } from "@/features/chat/sessions/DeleteSessionDialog";
import { InlineTitleEditControls } from "@/features/chat/sessions/InlineTitleEditControls";
import { TitleSelectionPopover } from "@/features/chat/sessions/TitleSelectionDialog";
import { useUpdateChatSessionTitle } from "@/features/chat/sessions/useChatSessionQueries";
import { useTitleCandidateGeneration } from "@/features/chat/sessions/useTitleCandidateGeneration";
import { useApiErrorHandler } from "@/hooks/api/useApiErrorHandler";
import type { ModelCapabilities } from "@/types/api/types.gen";
import type { Message } from "@/types/chat";
import type { SessionId, WireModelId } from "@/types/semantic-types.gen";
import { BEFORE_STREAM_START_REQUEST_SOURCE_MODE } from "@/types/workflow/contracts.gen";
import type { SessionDepartureCommand } from "./sessionDeparture";

type InlineTitleContext = {
  sessionId?: SessionId;
  canSendMessage: boolean;
  isTempMode?: boolean;
  selectedModel: WireModelId | null;
  modelCapabilities?: ModelCapabilities;
  persistedMutationUnavailableReason?: string;
};

type InlineTitleGeneration = {
  messages?: Message[];
  automationWorkflows?: readonly WorkflowDefinition[];
  autoTitle?: { isGenerating: boolean; stop: () => void };
};

type InlineTitleEditorActions = {
  onDelete?: SessionDepartureCommand;
  onTitleChange?: (title: string | null) => void;
};

type InlineTitleValue = {
  currentTitle: string | null;
  fallbackTitle: string;
};

type InlineTitleEditorProps = {
  title: InlineTitleValue;
  context: InlineTitleContext;
  generation?: InlineTitleGeneration;
  actions?: InlineTitleEditorActions;
};

export const InlineTitleEditor = ({
  title: { currentTitle, fallbackTitle },
  context: {
    sessionId,
    canSendMessage,
    selectedModel,
    modelCapabilities,
    persistedMutationUnavailableReason,
    isTempMode = false,
  },
  generation: { messages, automationWorkflows, autoTitle } = {},
  actions: { onDelete, onTitleChange } = {},
}: InlineTitleEditorProps) => {
  const { t } = useTranslation();
  const [isEditing, setIsEditing] = useState(false);
  const [editedTitle, setEditedTitle] = useState(currentTitle || "");
  const [showDeleteDialog, setShowDeleteDialog] = useState(false);
  const [showTitleSelection, setShowTitleSelection] = useState(false);
  const [generatedTitles, setGeneratedTitles] = useState<string[]>([]);
  const { mutate: updateTitle, isPending: isUpdating } = useUpdateChatSessionTitle();
  const {
    generate: generateCandidates,
    stop: handleStopCandidateGeneration,
    isGenerating: isGeneratingMultiple,
  } = useTitleCandidateGeneration();
  const { handleError, handleSuccess } = useApiErrorHandler("chat");
  const containerRef = useRef<HTMLDivElement>(null);

  const handleStartEdit = () => {
    if (persistedMutationUnavailableReason) return;
    setIsEditing(true);
    setEditedTitle(currentTitle || "");
  };

  const handleCancel = () => {
    setIsEditing(false);
    setEditedTitle(currentTitle || "");
  };

  const handleSave = () => {
    const trimmedTitle = editedTitle.trim();
    if (!trimmedTitle) {
      return;
    }

    if (isTempMode) {
      // For temp mode, just update local state
      onTitleChange?.(trimmedTitle);
      setIsEditing(false);
      return;
    }

    if (!sessionId || persistedMutationUnavailableReason) return;

    updateTitle(
      { sessionId, title: trimmedTitle },
      {
        onSuccess: () => {
          handleSuccess(t("chat.sessions.titleUpdateSuccess"));
          setIsEditing(false);
        },
        onError: (error) => {
          handleError(error, t("chat.sessions.titleUpdateError"));
        },
      },
    );
  };

  const candidateRequest = (model: WireModelId) => ({
    sessionId: isTempMode ? undefined : sessionId,
    conversationModel: model,
    model,
    messages,
    automationWorkflows,
    sourceMode: BEFORE_STREAM_START_REQUEST_SOURCE_MODE.MANUAL,
    modelCapabilities,
  });

  const handleGenerateMultipleTitles = () => {
    if (!canSendMessage || !selectedModel || persistedMutationUnavailableReason) return;

    // If titles already exist, just show the popover
    if (generatedTitles.length > 0) {
      setShowTitleSelection(true);
      return;
    }

    // Generate new titles (works for both temp and saved sessions)
    generateCandidates(candidateRequest(selectedModel), (titles) => {
      setGeneratedTitles(titles);
      setShowTitleSelection(true);
    });
  };

  const handleRegenerateTitles = () => {
    if (!canSendMessage || !selectedModel || persistedMutationUnavailableReason) return;

    generateCandidates(candidateRequest(selectedModel), setGeneratedTitles);
  };

  const handleSelectTitle = (title: string) => {
    if (isTempMode) {
      // For temp mode, just update local state
      onTitleChange?.(title);
      setShowTitleSelection(false);
      return;
    }

    if (!sessionId || persistedMutationUnavailableReason) return;

    updateTitle(
      { sessionId, title },
      {
        onSuccess: () => {
          handleSuccess(t("chat.sessions.titleUpdateSuccess"));
        },
        onError: (error) => {
          handleError(error, t("chat.sessions.titleUpdateError"));
        },
      },
    );
  };

  useEffect(() => {
    if (!isEditing) return;

    const handleClickOutside = (event: MouseEvent) => {
      if (containerRef.current && !containerRef.current.contains(event.target as Node)) {
        setIsEditing(false);
        setEditedTitle(currentTitle || "");
      }
    };

    document.addEventListener("mousedown", handleClickOutside);
    return () => {
      document.removeEventListener("mousedown", handleClickOutside);
    };
  }, [isEditing, currentTitle]);

  if (isEditing) {
    return (
      <div className="flex min-w-0 items-center gap-2 flex-1" ref={containerRef}>
        <InlineTitleEditControls
          state={{ title: editedTitle, isUpdating, persistedMutationUnavailableReason }}
          actions={{ onTitleChange: setEditedTitle, onSave: handleSave, onCancel: handleCancel }}
        />
      </div>
    );
  }

  return (
    <div className="flex min-w-0 items-center justify-end gap-1 flex-1 group md:justify-start" ref={containerRef}>
      {/* The mobile shell header already shows the title; avoid showing it twice. */}
      <div className="hidden min-w-0 flex-1 truncate text-left md:block">{currentTitle || fallbackTitle}</div>
      {autoTitle?.isGenerating && <AutoTitleProgress onStop={autoTitle.stop} />}
      <Button
        variant="ghost"
        size="icon-sm"
        onClick={(e) => {
          e.stopPropagation();
          handleStartEdit();
        }}
        title={persistedMutationUnavailableReason ?? t("chat.sessions.editTitle")}
        disabled={!canSendMessage || isGeneratingMultiple || Boolean(persistedMutationUnavailableReason)}
      >
        <Pencil className="h-4 w-4" />
      </Button>
      <TitleSelectionPopover
        open={showTitleSelection}
        onOpenChange={setShowTitleSelection}
        titles={generatedTitles}
        onSelect={handleSelectTitle}
        onRegenerate={handleRegenerateTitles}
        availability={{
          isRegenerating: isGeneratingMultiple,
          persistedMutationUnavailableReason,
          onStop: handleStopCandidateGeneration,
        }}
      >
        <Button
          variant="ghost"
          size="icon-sm"
          onClick={(e) => {
            e.stopPropagation();
            handleGenerateMultipleTitles();
          }}
          title={persistedMutationUnavailableReason ?? t("chat.sessions.autoGenerateMultipleTitles")}
          disabled={!canSendMessage || isGeneratingMultiple || Boolean(persistedMutationUnavailableReason)}
        >
          {isGeneratingMultiple && generatedTitles.length === 0 ? (
            <Loader2 className="h-4 w-4 animate-spin" />
          ) : (
            <Sparkles className="h-4 w-4" />
          )}
        </Button>
      </TitleSelectionPopover>
      {isGeneratingMultiple && generatedTitles.length === 0 && (
        <Button
          variant="ghost"
          size="icon-sm"
          onClick={(e) => {
            e.stopPropagation();
            handleStopCandidateGeneration();
          }}
          title={t("chat.sessions.stopTitleGeneration")}
          aria-label={t("chat.sessions.stopTitleGeneration")}
        >
          <Square className="h-4 w-4" />
        </Button>
      )}
      {!isTempMode && sessionId && (
        <>
          <DeleteTriggerButton
            size="icon-sm"
            onClick={(e) => {
              e.stopPropagation();
              setShowDeleteDialog(true);
            }}
            title={persistedMutationUnavailableReason ?? t("chat.sessions.deleteSession")}
            disabled={!canSendMessage || isGeneratingMultiple || Boolean(persistedMutationUnavailableReason)}
          />
          <DeleteSessionDialog
            open={showDeleteDialog}
            onOpenChange={setShowDeleteDialog}
            sessionId={sessionId}
            departureCommand={onDelete}
            persistedMutationUnavailableReason={persistedMutationUnavailableReason}
          />
        </>
      )}
    </div>
  );
};

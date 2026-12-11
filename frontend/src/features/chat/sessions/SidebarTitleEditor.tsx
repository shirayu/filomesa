import { Check, X } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { useUpdateChatSessionTitle } from "@/features/chat/sessions/useChatSessionQueries";
import { useApiErrorHandler } from "@/hooks/api/useApiErrorHandler";
import type { SessionId } from "@/types/semantic-types.gen";

interface SidebarTitleEditorProps {
  sessionId: SessionId;
  currentTitle: string | null;
  onFinish: () => void;
  persistedMutationUnavailableReason?: string;
}

export const SidebarTitleEditor = ({
  sessionId,
  currentTitle,
  onFinish,
  persistedMutationUnavailableReason,
}: SidebarTitleEditorProps) => {
  const { t } = useTranslation();
  const [editedTitle, setEditedTitle] = useState(currentTitle || "");
  const { mutate: updateTitle, isPending } = useUpdateChatSessionTitle();
  const { handleError, handleSuccess } = useApiErrorHandler("chat");
  const containerRef = useRef<HTMLDivElement>(null);

  const handleCancel = () => {
    setEditedTitle(currentTitle || "");
    onFinish();
  };

  const handleSave = () => {
    const trimmedTitle = editedTitle.trim();
    if (!trimmedTitle || persistedMutationUnavailableReason) {
      return;
    }

    updateTitle(
      { sessionId, title: trimmedTitle },
      {
        onSuccess: () => {
          handleSuccess(t("chat.sessions.titleUpdateSuccess"));
          onFinish();
        },
        onError: (error) => {
          handleError(error, t("chat.sessions.titleUpdateError"));
        },
      },
    );
  };

  const handleKeyDown = (e: React.KeyboardEvent) => {
    e.stopPropagation();
    if (e.key === "Enter") {
      e.preventDefault();
      handleSave();
    } else if (e.key === "Escape") {
      e.preventDefault();
      handleCancel();
    }
  };

  useEffect(() => {
    const handleClickOutside = (event: MouseEvent) => {
      if (containerRef.current && !containerRef.current.contains(event.target as Node)) {
        setEditedTitle(currentTitle || "");
        onFinish();
      }
    };

    document.addEventListener("mousedown", handleClickOutside);
    return () => {
      document.removeEventListener("mousedown", handleClickOutside);
    };
  }, [currentTitle, onFinish]);

  return (
    <div className="flex items-center gap-1 w-full" ref={containerRef}>
      <Input
        type="text"
        value={editedTitle}
        onChange={(e) => setEditedTitle(e.target.value)}
        onClick={(e) => e.stopPropagation()}
        onKeyDown={handleKeyDown}
        placeholder={t("chat.sessions.titlePlaceholder")}
        disabled={isPending}
        className="flex-1 h-7 text-sm px-2"
        autoFocus
      />
      <Button
        variant="ghost"
        size="icon-sm"
        className="flex-shrink-0"
        onClick={(e) => {
          e.stopPropagation();
          handleSave();
        }}
        disabled={isPending || !editedTitle.trim() || Boolean(persistedMutationUnavailableReason)}
        aria-label={t("common.actions.save")}
        title={persistedMutationUnavailableReason ?? t("common.actions.save")}
      >
        <Check className="h-3 w-3" />
      </Button>
      <Button
        variant="ghost"
        size="icon-sm"
        className="flex-shrink-0"
        onClick={(e) => {
          e.stopPropagation();
          handleCancel();
        }}
        disabled={isPending}
        title={t("common.actions.cancel")}
      >
        <X className="h-3 w-3" />
      </Button>
    </div>
  );
};

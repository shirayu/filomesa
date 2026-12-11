import { type ClipboardEvent, forwardRef, type KeyboardEvent } from "react";
import { useTranslation } from "react-i18next";
import { MEDIA_QUERIES } from "@/constants/breakpoints";
import { useMediaQuery } from "@/hooks/useMediaQuery";
import { AutoExpandingTextarea, type ResizeEdge } from "./AutoExpandingTextarea";

const RESIZE_HANDLES: ResizeEdge[] = ["top"];

interface ChatInputProps {
  inputValue: string;
  onInputChange: (value: string) => void;
  onSendMessage: () => void;
  onPasteText?: (text: string) => boolean;
  isLoading: boolean;
  canSend?: boolean;
  className?: string;
}

export const ChatInput = forwardRef<HTMLTextAreaElement, ChatInputProps>(
  ({ inputValue, onInputChange, onSendMessage, onPasteText, isLoading, canSend, className }, ref) => {
    const { t } = useTranslation();
    const isCompact = !useMediaQuery(MEDIA_QUERIES.md);
    const effectiveCanSend = canSend ?? inputValue.trim() !== "";
    const handleSendMessage = () => {
      if (!effectiveCanSend || isLoading) return;
      onSendMessage();
    };

    const handleKeyPress = (e: KeyboardEvent) => {
      if (e.key !== "Enter" || e.nativeEvent.isComposing) return;

      if (isCompact) {
        if (!e.ctrlKey && !e.metaKey) return;
        e.preventDefault();
        handleSendMessage();
        return;
      }

      if (!e.shiftKey) {
        e.preventDefault();
        handleSendMessage();
      }
    };

    const handlePaste = (event: ClipboardEvent<HTMLTextAreaElement>) => {
      const text = event.clipboardData.getData("text/plain");
      if (onPasteText?.(text)) {
        event.preventDefault();
      }
    };

    return (
      <AutoExpandingTextarea
        ref={ref}
        value={inputValue}
        onChange={(e) => onInputChange(e.target.value)}
        onKeyDown={handleKeyPress}
        onPaste={handlePaste}
        maxRows={Number.POSITIVE_INFINITY}
        maxHeight={isCompact ? "40vh" : "50vh"}
        resizeHandles={RESIZE_HANDLES}
        aria-label={t("chat.messageInputLabel")}
        placeholder={t("chat.messageInputPlaceholder")}
        data-chat-input-mode={isCompact ? "compact" : "desktop"}
        data-testid="chat-input"
        className={className}
      />
    );
  },
);

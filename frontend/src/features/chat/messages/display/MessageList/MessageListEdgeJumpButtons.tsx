import { ChevronDown, ChevronUp } from "lucide-react";
import type { TouchEvent, WheelEvent } from "react";
import { useTranslation } from "react-i18next";
import { Button } from "@/components/ui/button";
import { MEDIA_QUERIES } from "@/constants/breakpoints";
import { useMediaQuery } from "@/hooks/useMediaQuery";
import type { MessageListEdge } from "./useMessageListEdgeNavigation";

type MessageListEdgeJumpButtonsProps = {
  onScrollToEdge: (edge: MessageListEdge) => void;
};

// Taps here are programmatic navigation, not user scroll gestures, so keep the
// viewport root's scroll-intent handlers from seeing them.
const stopScrollIntent = (event: TouchEvent<HTMLElement> | WheelEvent<HTMLElement>) => event.stopPropagation();

/**
 * Mobile-only counterpart of the minimap's edge jump buttons.
 */
export const MessageListEdgeJumpButtons = ({ onScrollToEdge }: MessageListEdgeJumpButtonsProps) => {
  const { t } = useTranslation();
  const isDesktop = useMediaQuery(MEDIA_QUERIES.md);
  if (isDesktop) return null;

  const buttonClassName = "size-9 rounded-full bg-background/70 shadow-sm backdrop-blur-sm";

  return (
    <div
      className="absolute right-2 top-1/2 z-10 flex -translate-y-1/2 flex-col gap-2"
      data-testid="message-list-edge-jump-buttons"
      onTouchStart={stopScrollIntent}
      onTouchMove={stopScrollIntent}
      onWheel={stopScrollIntent}
    >
      <Button
        type="button"
        variant="outline"
        size="icon"
        className={buttonClassName}
        aria-label={t("chat.messageNavigation.jumpToTop")}
        onClick={() => onScrollToEdge("first")}
      >
        <ChevronUp className="h-4 w-4" />
      </Button>
      <Button
        type="button"
        variant="outline"
        size="icon"
        className={buttonClassName}
        aria-label={t("chat.messageNavigation.jumpToBottom")}
        onClick={() => onScrollToEdge("last")}
      >
        <ChevronDown className="h-4 w-4" />
      </Button>
    </div>
  );
};

import { GripVertical } from "lucide-react";
import { type KeyboardEvent as ReactKeyboardEvent, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { Button } from "@/components/ui/button";

export type AttachmentReorderHandleProps = {
  index: number;
  count: number;
  onReorder: (fromIndex: number, toIndex: number) => void;
  targetSelector: string;
  dataKey?: string;
};

export const AttachmentReorderHandle = ({
  index,
  count,
  onReorder,
  targetSelector,
  dataKey = "attachmentReorderIndex",
}: AttachmentReorderHandleProps) => {
  const { t } = useTranslation();
  const [grabbedIndex, setGrabbedIndex] = useState<number | null>(null);
  const originalIndexRef = useRef<number | null>(null);
  const move = (from: number, to: number) => {
    if (to < 0 || to >= count) return;
    onReorder(from, to);
    setGrabbedIndex(to);
  };
  // biome-ignore lint/complexity/noExcessiveCognitiveComplexity: keyboard reorder keys form one closed interaction contract
  const onKeyDown = (event: ReactKeyboardEvent) => {
    if (event.key === " ") {
      event.preventDefault();
      if (grabbedIndex === null) {
        originalIndexRef.current = index;
        setGrabbedIndex(index);
      } else {
        setGrabbedIndex(null);
        originalIndexRef.current = null;
      }
      return;
    }
    if (grabbedIndex !== null && ["ArrowUp", "ArrowLeft", "ArrowDown", "ArrowRight"].includes(event.key)) {
      event.preventDefault();
      const direction = event.key === "ArrowUp" || event.key === "ArrowLeft" ? -1 : 1;
      move(grabbedIndex, grabbedIndex + direction);
      return;
    }
    if (event.key === "Escape" && grabbedIndex !== null) {
      event.preventDefault();
      if (originalIndexRef.current !== null && originalIndexRef.current !== grabbedIndex) {
        onReorder(grabbedIndex, originalIndexRef.current);
      }
      setGrabbedIndex(null);
      originalIndexRef.current = null;
      return;
    }
    if (event.key === "Enter" && grabbedIndex !== null) {
      event.preventDefault();
      setGrabbedIndex(null);
      originalIndexRef.current = null;
    }
  };
  return (
    <>
      <Button
        type="button"
        variant="ghost"
        size="icon-sm"
        className="shrink-0 touch-none cursor-grab text-muted-foreground active:cursor-grabbing"
        aria-label={t("chat.attachment.reorderHandle", { position: index + 1 })}
        aria-grabbed={grabbedIndex === index}
        onKeyDown={onKeyDown}
        onPointerDown={(event) => {
          event.currentTarget.setPointerCapture(event.pointerId);
          originalIndexRef.current = index;
          setGrabbedIndex(index);
        }}
        onPointerMove={(event) => {
          if (grabbedIndex === null || !event.currentTarget.hasPointerCapture(event.pointerId)) return;
          const target = document
            .elementsFromPoint(event.clientX, event.clientY)
            .map((element) => element.closest<HTMLElement>(targetSelector))
            .find((element): element is HTMLElement => element !== null);
          const targetIndex = target ? Number(target.dataset[dataKey]) : -1;
          if (Number.isInteger(targetIndex) && targetIndex !== grabbedIndex) move(grabbedIndex, targetIndex);
        }}
        onPointerUp={(event) => {
          if (event.currentTarget.hasPointerCapture(event.pointerId))
            event.currentTarget.releasePointerCapture(event.pointerId);
          setGrabbedIndex(null);
          originalIndexRef.current = null;
        }}
      >
        <GripVertical className="size-4" aria-hidden="true" />
      </Button>
      <span className="sr-only" aria-live="polite">
        {grabbedIndex === null ? "" : t("chat.attachment.reorderPosition", { position: grabbedIndex + 1, count })}
      </span>
    </>
  );
};

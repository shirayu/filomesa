import { forwardRef, useCallback, useEffect, useId, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { Button } from "@/components/ui/button";
import { cn, textFieldClassName } from "@/lib/utils";

export type ResizeEdge = "top" | "bottom"; // contract-duplicate-ok: textarea resize handle edge, unrelated to the generated SessionOpenScrollPosition contract

interface AutoExpandingTextareaProps extends React.TextareaHTMLAttributes<HTMLTextAreaElement> {
  maxHeight?: string;
  maxRows?: number;
  minRows?: number;
  lineHeight?: number;
  resizeHandles?: ResizeEdge[];
}

const DEFAULT_MAX_ROWS = 7;
const DEFAULT_LINE_HEIGHT = 24;
const DEFAULT_MIN_ROWS = 3;
const NO_RESIZE_HANDLES: ResizeEdge[] = [];

type ResizeSession = {
  edge: ResizeEdge;
  startHeight: number;
  startY: number;
};

const resolveResizeKeyHeight = (
  key: string,
  edge: ResizeEdge,
  bounds: { currentHeight: number; minHeight: number; maxHeight: number; lineHeight: number },
) => {
  const { currentHeight, minHeight, maxHeight, lineHeight } = bounds;
  const growKey = edge === "bottom" ? "ArrowDown" : "ArrowUp";
  const shrinkKey = edge === "bottom" ? "ArrowUp" : "ArrowDown";

  if (key === growKey) return currentHeight + lineHeight;
  if (key === shrinkKey) return currentHeight - lineHeight;
  if (key === "Home") return minHeight;
  if (key === "End" && Number.isFinite(maxHeight)) return maxHeight;
  return null;
};

const resolveMaxHeight = (value: string | undefined, fallback: number) => {
  if (!value) return fallback;
  const numericValue = Number.parseFloat(value);
  if (!Number.isFinite(numericValue)) return fallback;
  if (value.trim().endsWith("vh")) return (window.innerHeight * numericValue) / 100;
  if (value.trim().endsWith("px")) return numericValue;
  return fallback;
};

export const AutoExpandingTextarea = forwardRef<HTMLTextAreaElement, AutoExpandingTextareaProps>(
  (
    {
      maxHeight: maxHeightValue,
      maxRows = DEFAULT_MAX_ROWS,
      minRows = DEFAULT_MIN_ROWS,
      lineHeight = DEFAULT_LINE_HEIGHT,
      resizeHandles = NO_RESIZE_HANDLES,
      value,
      className,
      onChange,
      onFocus,
      ...props
    },
    ref,
  ) => {
    const { t } = useTranslation();
    // lint: primitive-type-exempt - DOM control identifier
    const generatedId = useId();
    const internalRef = useRef<HTMLTextAreaElement>(null);
    const textareaRef = (ref as React.RefObject<HTMLTextAreaElement>) || internalRef;
    const frameRef = useRef<number | null>(null);
    const previousOverflowYRef = useRef<"auto" | "hidden" | null>(null);
    const manualHeightRef = useRef<number | null>(null);
    const resizeSessionRef = useRef<ResizeSession | null>(null);
    const [manualHeight, setManualHeight] = useState<number | null>(null);
    // lint: primitive-type-exempt - DOM control identifier
    const textareaId = props.id ?? generatedId;
    const textareaName = props.name ?? textareaId;

    const getMaxHeight = useCallback(
      () => resolveMaxHeight(maxHeightValue, lineHeight * maxRows),
      [lineHeight, maxHeightValue, maxRows],
    );

    // biome-ignore lint/correctness/useExhaustiveDependencies: textareaRef is a ref and should not be in dependencies
    const adjustHeight = useCallback(() => {
      const textarea = textareaRef.current;
      if (!textarea) return;

      if (manualHeightRef.current === null) {
        textarea.style.height = "auto";
      }
      const scrollHeight = textarea.scrollHeight;
      const minHeight = lineHeight * minRows;
      const maxHeight = getMaxHeight();
      const requestedHeight = manualHeightRef.current ?? scrollHeight;
      const newHeight = Math.max(minHeight, Math.min(requestedHeight, maxHeight));
      const overflowY = scrollHeight > newHeight ? "auto" : "hidden";
      const nextHeight = `${newHeight}px`;

      if (textarea.style.height !== nextHeight) {
        textarea.style.height = nextHeight;
      }

      if (manualHeightRef.current !== null && manualHeightRef.current !== newHeight) {
        manualHeightRef.current = newHeight;
        setManualHeight(newHeight);
      }

      if (previousOverflowYRef.current !== overflowY) {
        textarea.style.overflowY = overflowY;
        previousOverflowYRef.current = overflowY;
      }
    }, [getMaxHeight, minRows, lineHeight]);

    const scheduleAdjustHeight = useCallback(() => {
      if (frameRef.current !== null) {
        cancelAnimationFrame(frameRef.current);
      }

      frameRef.current = requestAnimationFrame(() => {
        frameRef.current = null;
        adjustHeight();
      });
    }, [adjustHeight]);

    useEffect(() => {
      // Keep textarea height in sync when controlled value is changed externally.
      if (value === undefined || value === null) {
        scheduleAdjustHeight();
        return;
      }
      scheduleAdjustHeight();
    }, [scheduleAdjustHeight, value]);

    useEffect(() => {
      window.addEventListener("resize", scheduleAdjustHeight);
      return () => window.removeEventListener("resize", scheduleAdjustHeight);
    }, [scheduleAdjustHeight]);

    useEffect(() => {
      return () => {
        if (frameRef.current !== null) {
          cancelAnimationFrame(frameRef.current);
        }
      };
    }, []);

    const handleChange = (e: React.ChangeEvent<HTMLTextAreaElement>) => {
      onChange?.(e);
      scheduleAdjustHeight();
    };

    const handleFocus = (e: React.FocusEvent<HTMLTextAreaElement>) => {
      onFocus?.(e);
      scheduleAdjustHeight();
    };

    const getHeightBounds = useCallback(() => {
      const minHeight = lineHeight * minRows;
      const maxHeight = getMaxHeight();
      return { minHeight, maxHeight };
    }, [getMaxHeight, lineHeight, minRows]);

    const getCurrentHeight = useCallback(() => {
      const textarea = textareaRef.current;
      if (!textarea) return lineHeight * minRows;
      const styleHeight = Number.parseFloat(textarea.style.height);
      return Number.isFinite(styleHeight) ? styleHeight : textarea.getBoundingClientRect().height;
    }, [lineHeight, minRows, textareaRef]);

    const setResizedHeight = useCallback(
      (height: number) => {
        const { minHeight, maxHeight } = getHeightBounds();
        const nextHeight = Math.max(minHeight, Math.min(height, maxHeight));
        manualHeightRef.current = nextHeight;
        setManualHeight(nextHeight);
        scheduleAdjustHeight();
      },
      [getHeightBounds, scheduleAdjustHeight],
    );

    const handlePointerMove = useCallback(
      (event: globalThis.PointerEvent) => {
        const session = resizeSessionRef.current;
        if (!session) return;
        const delta = event.clientY - session.startY;
        setResizedHeight(session.startHeight + (session.edge === "bottom" ? delta : -delta));
      },
      [setResizedHeight],
    );

    const stopResize = useCallback(
      function stop() {
        resizeSessionRef.current = null;
        window.removeEventListener("pointermove", handlePointerMove);
        window.removeEventListener("pointerup", stop);
      },
      [handlePointerMove],
    );

    const handlePointerDown = useCallback(
      (edge: ResizeEdge) => (event: React.PointerEvent<HTMLButtonElement>) => {
        if (props.disabled) return;
        resizeSessionRef.current = {
          edge,
          startHeight: getCurrentHeight(),
          startY: event.clientY,
        };
        event.currentTarget.setPointerCapture?.(event.pointerId);
        window.addEventListener("pointermove", handlePointerMove);
        window.addEventListener("pointerup", stopResize);
        event.preventDefault();
      },
      [getCurrentHeight, handlePointerMove, props.disabled, stopResize],
    );

    const handleResizeKeyDown = useCallback(
      (edge: ResizeEdge) => (event: React.KeyboardEvent<HTMLButtonElement>) => {
        const { minHeight, maxHeight } = getHeightBounds();
        const currentHeight = manualHeightRef.current ?? getCurrentHeight();
        const nextHeight = resolveResizeKeyHeight(event.key, edge, { currentHeight, minHeight, maxHeight, lineHeight });
        if (nextHeight === null || props.disabled) return;

        event.preventDefault();
        setResizedHeight(nextHeight);
      },
      [getCurrentHeight, getHeightBounds, lineHeight, props.disabled, setResizedHeight],
    );

    useEffect(() => stopResize, [stopResize]);

    return (
      <div className="relative w-full">
        {resizeHandles.map((edge) => (
          <Button
            key={edge}
            type="button"
            variant="ghost"
            size="sm"
            hitArea="none"
            aria-label={t("chat.actions.resizeInput")}
            disabled={props.disabled}
            className={cn(
              "group absolute inset-x-2 z-10 h-3 w-auto min-w-0 cursor-ns-resize rounded-full bg-transparent p-0",
              edge === "bottom" ? "-bottom-1" : "-top-1",
              "hover:bg-muted focus-visible:bg-muted",
            )}
            onKeyDown={handleResizeKeyDown(edge)}
            onPointerDown={handlePointerDown(edge)}
          >
            <span className="h-0.5 w-8 rounded-full bg-transparent group-hover:bg-muted-foreground/50 group-focus-visible:bg-muted-foreground/50" />
          </Button>
        ))}
        <textarea
          ref={textareaRef}
          id={textareaId}
          name={textareaName}
          value={value}
          onChange={handleChange}
          onFocus={handleFocus}
          className={cn("w-full resize-none px-3 py-2", textFieldClassName, className)}
          style={{
            height: manualHeight === null ? undefined : `${manualHeight}px`,
            minHeight: `${lineHeight * minRows}px`,
            maxHeight: maxHeightValue ?? (Number.isFinite(maxRows) ? `${lineHeight * maxRows}px` : "none"),
            overflowY: "hidden",
          }}
          rows={minRows}
          {...props}
        />
      </div>
    );
  },
);

AutoExpandingTextarea.displayName = "AutoExpandingTextarea";

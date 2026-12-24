import { createContext, type ReactNode, useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";
import { useModalActivity } from "@/components/ui/modal-activity";
import type { ImportedChatPortableDocument } from "@/features/chat/import-export/chatImportParser";
import { useLatestRef } from "@/hooks/useLatestRef";
import type { AttachmentInputItem, DropAvailability, DropUnavailableReason } from "./attachmentIngestion";
import { handleChatExportCandidateDrop } from "./chatExportDropRouting";
import type { DropDataTransfer } from "./dropDataTransfer";
import { ImageDropDimmingBackdrop } from "./ImageDropDimmingBackdrop";
import { useAttachmentIngestionFeedback } from "./useAttachmentIngestionFeedback";

export type ImageDropTargetKind = "composer" | "message-edit";

export interface ImageDropTarget {
  kind: ImageDropTargetKind;
  priority: number;
  availability: DropAvailability;
  onItems: (items: readonly AttachmentInputItem[]) => void;
  /** Called instead of onItems when the dropped file is a valid chat session export. */
  onChatExportFile?: (file: File, data: ImportedChatPortableDocument) => void;
  /** Called instead of onItems when the dropped file is a ZIP chat session export. */
  onChatZipFile?: (file: File) => void;
}

interface RegisteredTarget {
  token: symbol;
  order: number;
  getTarget: () => ImageDropTarget | null;
}

interface ImageDropContextValue {
  register: (token: symbol, getTarget: () => ImageDropTarget | null) => () => void;
  notifyTargetChanged: (token: symbol) => void;
}

const ImageDropContext = createContext<ImageDropContextValue | null>(null);

export interface ImageDropTargetDisplay {
  isTargeted: boolean;
  isAvailable: boolean;
  unavailableReason: DropUnavailableReason | null;
}

interface ImageDropDisplayState {
  isFileDragActive: boolean;
  targetToken: symbol | null;
  targetKind: ImageDropTargetKind | null;
  availability: DropAvailability | null;
}

const EMPTY_DISPLAY_STATE: ImageDropDisplayState = {
  isFileDragActive: false,
  targetToken: null,
  targetKind: null,
  availability: null,
};

const ImageDropDisplayContext = createContext<ImageDropDisplayState>(EMPTY_DISPLAY_STATE);

const isFileDrag = (event: DragEvent): boolean => event.dataTransfer?.types.includes("Files") ?? false;

export const classifyDropItems = (dataTransfer: DropDataTransfer): AttachmentInputItem[] => {
  if (!dataTransfer.items || dataTransfer.items.length === 0) {
    return Array.from(dataTransfer.files, (file) => ({ kind: "file" as const, file }));
  }

  return Array.from(dataTransfer.items).flatMap<AttachmentInputItem>((item) => {
    if (item.kind !== "file") return [];
    const entry = item.webkitGetAsEntry?.();
    if (entry?.isDirectory) {
      return [{ kind: "directory" as const, name: entry.name }];
    }
    const file = item.getAsFile?.();
    return file ? [{ kind: "file" as const, file }] : [];
  });
};

export const ImageDropProvider = ({ children }: { children: ReactNode }) => {
  const { reportUnavailable } = useAttachmentIngestionFeedback();
  const { isModalActive } = useModalActivity();
  const targetsRef = useRef<RegisteredTarget[]>([]);
  const orderRef = useRef(0);
  const dragDepthRef = useRef(0);
  const dragSessionActiveRef = useRef(false);
  const suppressedUntilDropRef = useRef(false);
  const [displayState, setDisplayState] = useState<ImageDropDisplayState>(EMPTY_DISPLAY_STATE);

  const selectedTarget = useCallback((): { registration: RegisteredTarget; target: ImageDropTarget } | null => {
    const candidates = targetsRef.current.flatMap((registration) => {
      const target = registration.getTarget();
      return target ? [{ registration, target }] : [];
    });
    return (
      candidates.sort(
        (left, right) =>
          right.target.priority - left.target.priority || right.registration.order - left.registration.order,
      )[0] ?? null
    );
  }, []);

  const syncDisplayState = useCallback(() => {
    if (!dragSessionActiveRef.current || suppressedUntilDropRef.current) return;
    const selected = selectedTarget();
    setDisplayState({
      isFileDragActive: true,
      targetToken: selected?.registration.token ?? null,
      targetKind: selected?.target.kind ?? null,
      availability: selected?.target.availability ?? null,
    });
  }, [selectedTarget]);

  const register = useCallback(
    (token: symbol, getTarget: () => ImageDropTarget | null) => {
      targetsRef.current.push({ token, getTarget, order: orderRef.current++ });
      syncDisplayState();
      return () => {
        targetsRef.current = targetsRef.current.filter((candidate) => candidate.token !== token);
        syncDisplayState();
      };
    },
    [syncDisplayState],
  );

  const notifyTargetChanged = useCallback(
    (_token: symbol) => {
      syncDisplayState();
    },
    [syncDisplayState],
  );

  const resetDrag = useCallback(() => {
    dragDepthRef.current = 0;
    setDisplayState(EMPTY_DISPLAY_STATE);
  }, []);

  const setSelectedTargetDropEffect = useCallback(
    (event: DragEvent) => {
      if (!event.dataTransfer) return;
      event.dataTransfer.dropEffect = selectedTarget()?.target.availability.enabled ? "copy" : "none";
    },
    [selectedTarget],
  );

  const getAvailableDropTarget = useCallback((): ImageDropTarget | null => {
    const selected = selectedTarget();
    if (!selected) return null;
    if (selected.target.availability.enabled) return selected.target;
    reportUnavailable(selected.target.availability.reason);
    return null;
  }, [reportUnavailable, selectedTarget]);

  const isDropSuppressed = useCallback(() => isModalActive || suppressedUntilDropRef.current, [isModalActive]);

  useEffect(() => {
    if (!isModalActive || !dragSessionActiveRef.current) return;
    suppressedUntilDropRef.current = true;
    resetDrag();
  }, [isModalActive, resetDrag]);

  useEffect(() => {
    const finishDragSession = () => {
      resetDrag();
      dragSessionActiveRef.current = false;
      suppressedUntilDropRef.current = false;
    };
    const handleDragEnter = (event: DragEvent) => {
      if (!isFileDrag(event)) return;
      event.preventDefault();
      event.stopPropagation();
      if (!dragSessionActiveRef.current) {
        dragSessionActiveRef.current = true;
        suppressedUntilDropRef.current = isModalActive;
        dragDepthRef.current = 0;
      }
      dragDepthRef.current += 1;
      if (isModalActive || suppressedUntilDropRef.current) {
        suppressedUntilDropRef.current = true;
        setDisplayState(EMPTY_DISPLAY_STATE);
        return;
      }
      syncDisplayState();
    };
    const handleDragLeave = (event: DragEvent) => {
      if (!isFileDrag(event)) return;
      event.preventDefault();
      event.stopPropagation();
      dragDepthRef.current = Math.max(0, dragDepthRef.current - 1);
      if (dragDepthRef.current === 0) finishDragSession();
    };
    const handleDragOver = (event: DragEvent) => {
      if (!isFileDrag(event)) return;
      event.preventDefault();
      event.stopPropagation();
      if (isModalActive || suppressedUntilDropRef.current) {
        suppressedUntilDropRef.current = true;
        resetDrag();
        if (event.dataTransfer) event.dataTransfer.dropEffect = "none";
        return;
      }
      setSelectedTargetDropEffect(event);
      syncDisplayState();
    };
    const handleDrop = (event: DragEvent) => {
      if (!isFileDrag(event)) return;
      event.preventDefault();
      event.stopPropagation();
      const suppressed = isDropSuppressed();
      finishDragSession();
      if (suppressed) return;
      if (!event.dataTransfer) return;
      const target = getAvailableDropTarget();
      if (!target) return;
      const items = classifyDropItems(event.dataTransfer);
      if (handleChatExportCandidateDrop(target, items)) return;
      target.onItems(items);
    };

    window.addEventListener("dragenter", handleDragEnter);
    window.addEventListener("dragleave", handleDragLeave);
    window.addEventListener("dragover", handleDragOver);
    window.addEventListener("drop", handleDrop);
    window.addEventListener("dragend", finishDragSession);
    return () => {
      window.removeEventListener("dragenter", handleDragEnter);
      window.removeEventListener("dragleave", handleDragLeave);
      window.removeEventListener("dragover", handleDragOver);
      window.removeEventListener("drop", handleDrop);
      window.removeEventListener("dragend", finishDragSession);
    };
  }, [
    getAvailableDropTarget,
    isDropSuppressed,
    isModalActive,
    resetDrag,
    setSelectedTargetDropEffect,
    syncDisplayState,
  ]);

  const value = useMemo(() => ({ register, notifyTargetChanged }), [notifyTargetChanged, register]);

  return (
    <ImageDropContext.Provider value={value}>
      <ImageDropDisplayContext.Provider value={displayState}>
        {children}
        {displayState.isFileDragActive && displayState.targetToken && <ImageDropDimmingBackdrop />}
      </ImageDropDisplayContext.Provider>
    </ImageDropContext.Provider>
  );
};

export const useImageDropTarget = (target: ImageDropTarget | null): ImageDropTargetDisplay => {
  const context = useContext(ImageDropContext);
  const displayState = useContext(ImageDropDisplayContext);
  const [token] = useState(() => Symbol("image-drop-target"));
  const targetRef = useLatestRef(target);

  useEffect(() => {
    if (!context) return;
    return context.register(token, () => targetRef.current);
  }, [context, token, targetRef]);

  useEffect(() => {
    if (!context || targetRef.current !== target) return;
    context.notifyTargetChanged(token);
  }, [context, target, token, targetRef]);

  const isTargeted = displayState.isFileDragActive && displayState.targetToken === token;
  return {
    isTargeted,
    isAvailable: isTargeted && displayState.availability?.enabled === true,
    unavailableReason:
      isTargeted && displayState.availability?.enabled === false ? displayState.availability.reason : null,
  };
};

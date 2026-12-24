import { useRef } from "react";
import type { StreamingCallbacks } from "../hooks/useChatStreaming.types";
import type { useChatWorkflowState } from "./useChatWorkflowState";

type ApplyInteractions = ReturnType<typeof useChatWorkflowState>["applyStreamFinishedInteractions"];
type StreamFinishedHandler = NonNullable<StreamingCallbacks["onStreamFinished"]>;

/** Applies workflow results of a finished stream; the composer registers its fill action on the ref. */
export const useStreamFinishedEffects = (applyInteractions: ApplyInteractions) => {
  const fillComposerTextRef = useRef<((text: string) => void) | null>(null);
  const onStreamFinished: StreamFinishedHandler = ({ interactionStates, composerActions }) => {
    applyInteractions(interactionStates ?? []);
    const lastComposerAction = composerActions.at(-1);
    if (lastComposerAction) fillComposerTextRef.current?.(lastComposerAction.text);
  };
  return { fillComposerTextRef, onStreamFinished };
};

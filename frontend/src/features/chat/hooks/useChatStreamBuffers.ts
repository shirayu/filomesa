import { useCallback, useEffect, useRef, useState } from "react";
import { v4 as uuidv4 } from "uuid";
import type { MessageId, PartId } from "@/types/semantic-types.gen";
import { parsePartId } from "@/types/semantic-types.gen";
import type { StreamBuffers } from "./selectors/chatSelectors";

export const useChatStreamBuffers = () => {
  const [streamBuffers, setStreamBuffers] = useState<StreamBuffers>(() => new Map());
  const streamBuffersRef = useRef<StreamBuffers>(streamBuffers);
  const [memoryAuditEnabled] = useState(() => new URLSearchParams(window.location.search).get("memory-audit") === "1");

  useEffect(() => {
    if (!memoryAuditEnabled) {
      return;
    }

    const root = document.documentElement;
    root.dataset.memoryAuditStreamBufferCount = String(streamBuffers.size);
    return () => {
      root.removeAttribute("data-memory-audit-stream-buffer-count");
    };
  }, [memoryAuditEnabled, streamBuffers.size]);

  const updateStreamBuffersState = useCallback((updater: (current: StreamBuffers) => StreamBuffers) => {
    const next = updater(streamBuffersRef.current);
    streamBuffersRef.current = next;
    setStreamBuffers(next);
  }, []);

  const initializeStreamBuffer = useCallback(
    (messageId: MessageId, answerPartId: PartId, initialContent: string) => {
      updateStreamBuffersState((current) => {
        const next = new Map(current);
        const prev = next.get(messageId);
        next.set(messageId, {
          content: prev?.content ?? initialContent,
          reasoningText: prev?.reasoningText ?? "",
          answerPartId,
          reasoningPartId: prev?.reasoningPartId ?? null,
          partTelemetry: prev?.partTelemetry ?? new Map(),
          transitionTelemetry: prev?.transitionTelemetry ?? [],
        });
        return next;
      });
    },
    [updateStreamBuffersState],
  );

  const setReasoningPartId = useCallback(
    (messageId: MessageId, reasoningPartId: PartId) => {
      updateStreamBuffersState((current) => {
        const prev = current.get(messageId);
        if (!prev) return current;
        const next = new Map(current);
        next.set(messageId, { ...prev, reasoningPartId });
        return next;
      });
    },
    [updateStreamBuffersState],
  );

  const updateMessageContentBuffer = useCallback(
    (messageId: MessageId, content: string) => {
      updateStreamBuffersState((current) => {
        const next = new Map(current);
        const prev = next.get(messageId);
        next.set(messageId, {
          content,
          reasoningText: prev?.reasoningText ?? "",
          answerPartId: prev?.answerPartId ?? parsePartId(uuidv4()),
          reasoningPartId: prev?.reasoningPartId ?? null,
          partTelemetry: prev?.partTelemetry ?? new Map(),
          transitionTelemetry: prev?.transitionTelemetry ?? [],
        });
        return next;
      });
    },
    [updateStreamBuffersState],
  );

  const updateMessageReasoningBuffer = useCallback(
    (messageId: MessageId, reasoningText: string) => {
      updateStreamBuffersState((current) => {
        const next = new Map(current);
        const prev = next.get(messageId);
        next.set(messageId, {
          content: prev?.content ?? "",
          reasoningText,
          answerPartId: prev?.answerPartId ?? parsePartId(uuidv4()),
          reasoningPartId: prev?.reasoningPartId ?? null,
          partTelemetry: prev?.partTelemetry ?? new Map(),
          transitionTelemetry: prev?.transitionTelemetry ?? [],
        });
        return next;
      });
    },
    [updateStreamBuffersState],
  );

  const removeStreamBuffer = useCallback((messageId: MessageId) => {
    setStreamBuffers((current) => {
      if (!current.has(messageId)) return current;
      const next = new Map(current);
      next.delete(messageId);
      streamBuffersRef.current = next;
      return next;
    });
  }, []);

  const updateStreamBufferId = useCallback((oldId: MessageId, newId: MessageId) => {
    setStreamBuffers((current) => {
      const buffer = current.get(oldId);
      if (!buffer) return current;
      const next = new Map(current);
      next.delete(oldId);
      next.set(newId, buffer);
      streamBuffersRef.current = next;
      return next;
    });
  }, []);

  const clearStreamBuffers = useCallback(() => {
    setStreamBuffers((current) => {
      if (current.size === 0) return current;
      const next = new Map();
      streamBuffersRef.current = next;
      return next;
    });
  }, []);

  return {
    streamBuffers,
    streamBuffersRef,
    initializeStreamBuffer,
    setReasoningPartId,
    updateMessageContentBuffer,
    updateMessageReasoningBuffer,
    removeStreamBuffer,
    updateStreamBufferId,
    clearStreamBuffers,
    updateStreamBuffersState,
  };
};

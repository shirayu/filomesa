import type { Dispatch, MutableRefObject, SetStateAction } from "react";
import { useEffect, useMemo, useRef, useState } from "react";
import {
  type DurationMilliseconds,
  parseDurationMilliseconds,
  trustedDurationMilliseconds,
} from "@/types/semantic-types.gen";

const UPDATE_INTERVAL_MS = trustedDurationMilliseconds(250);
const VISIBILITY_DELAY_MS = trustedDurationMilliseconds(600);
const SMOOTHING_ALPHA = 0.35;
interface UseStreamingProgressMetricsParams {
  content: string;
  reasoningText: string;
  isStreaming: boolean;
}
interface TokenSample {
  timestamp: number;
  chunks: number;
}

interface UpdateReasoningProgressParams {
  now: number;
  latestReasoningText: string;
  latestContent: string;
  reasoningStartedAtRef: MutableRefObject<number | null>;
  reasoningCompletedAtRef: MutableRefObject<number | null>;
  setReasoningElapsedMs: Dispatch<SetStateAction<DurationMilliseconds | null>>;
  setIsReasoningCompleted: Dispatch<SetStateAction<boolean>>;
}

const updateReasoningProgress = ({
  now,
  latestReasoningText,
  latestContent,
  reasoningStartedAtRef,
  reasoningCompletedAtRef,
  setReasoningElapsedMs,
  setIsReasoningCompleted,
}: UpdateReasoningProgressParams) => {
  if (!reasoningStartedAtRef.current && latestReasoningText.length > 0) {
    reasoningStartedAtRef.current = now;
    setReasoningElapsedMs(trustedDurationMilliseconds(0));
  }
  if (reasoningStartedAtRef.current && !reasoningCompletedAtRef.current && latestContent.length > 0) {
    reasoningCompletedAtRef.current = now;
    setIsReasoningCompleted(true);
  }
  if (reasoningStartedAtRef.current) {
    const reasoningEnd = reasoningCompletedAtRef.current ?? now;
    setReasoningElapsedMs(parseDurationMilliseconds(Math.max(0, reasoningEnd - reasoningStartedAtRef.current)));
  }
};

interface UpdateFirstTokenAndElapsedParams {
  now: number;
  startedAt: number;
  currentChunks: number;
  firstTokenAtRef: MutableRefObject<number | null>;
  previousSampleRef: MutableRefObject<TokenSample | null>;
  setTtftMs: Dispatch<SetStateAction<DurationMilliseconds | null>>;
  setPhaseElapsedMs: Dispatch<SetStateAction<DurationMilliseconds>>;
  setSmoothedSpeed: Dispatch<SetStateAction<number>>;
}

const updateFirstTokenAndElapsed = ({
  now,
  startedAt,
  currentChunks,
  firstTokenAtRef,
  previousSampleRef,
  setTtftMs,
  setPhaseElapsedMs,
  setSmoothedSpeed,
}: UpdateFirstTokenAndElapsedParams): boolean => {
  const firstTokenAt = firstTokenAtRef.current;
  if (firstTokenAt !== null) {
    setPhaseElapsedMs(parseDurationMilliseconds(now - firstTokenAt));
    return false;
  }
  if (currentChunks > 0) {
    firstTokenAtRef.current = now;
    setTtftMs(parseDurationMilliseconds(now - startedAt));
    setPhaseElapsedMs(trustedDurationMilliseconds(0));
    previousSampleRef.current = {
      timestamp: now,
      chunks: currentChunks,
    };
    setSmoothedSpeed(0);
    return true;
  }
  setPhaseElapsedMs(parseDurationMilliseconds(now - startedAt));
  return true;
};

interface UpdateSmoothedSpeedParams {
  now: number;
  currentChunks: number;
  previousSampleRef: MutableRefObject<TokenSample | null>;
  setSmoothedSpeed: Dispatch<SetStateAction<number>>;
}

const updateSmoothedSpeed = ({
  now,
  currentChunks,
  previousSampleRef,
  setSmoothedSpeed,
}: UpdateSmoothedSpeedParams) => {
  const previous = previousSampleRef.current;
  if (previous) {
    const chunkDelta = Math.max(0, currentChunks - previous.chunks);
    const timeDeltaSeconds = Math.max((now - previous.timestamp) / 1000, 0.001);
    const instantSpeed = chunkDelta / timeDeltaSeconds;
    setSmoothedSpeed((current) =>
      current === 0 ? instantSpeed : current * (1 - SMOOTHING_ALPHA) + instantSpeed * SMOOTHING_ALPHA,
    );
  }
  previousSampleRef.current = {
    timestamp: now,
    chunks: currentChunks,
  };
};

export interface StreamingProgressMetrics {
  phaseElapsedMs: DurationMilliseconds;
  ttftMs: DurationMilliseconds | null;
  reasoningElapsedMs: DurationMilliseconds | null;
  formattedSpeed: string;
  isVisible: boolean;
  hasFirstToken: boolean;
  isReasoningCompleted: boolean;
}

export const useStreamingProgressMetrics = ({
  content,
  reasoningText,
  isStreaming,
}: UseStreamingProgressMetricsParams): StreamingProgressMetrics => {
  const [phaseElapsedMs, setPhaseElapsedMs] = useState(trustedDurationMilliseconds(0));
  const [smoothedSpeed, setSmoothedSpeed] = useState(0);
  const [isVisible, setIsVisible] = useState(false);
  const [ttftMs, setTtftMs] = useState<DurationMilliseconds | null>(null);
  const [reasoningElapsedMs, setReasoningElapsedMs] = useState<DurationMilliseconds | null>(null);
  const [isReasoningCompleted, setIsReasoningCompleted] = useState(false);
  const startedAtRef = useRef<number | null>(null);
  const firstTokenAtRef = useRef<number | null>(null);
  const reasoningStartedAtRef = useRef<number | null>(null);
  const reasoningCompletedAtRef = useRef<number | null>(null);
  const chunkCountRef = useRef(0);
  const previousSampleRef = useRef<TokenSample | null>(null);
  const visibilityTimeoutRef = useRef<number | null>(null);
  const latestContentRef = useRef(content);
  const latestReasoningRef = useRef(reasoningText);
  const observedContentRef = useRef(content);
  const observedReasoningRef = useRef(reasoningText);
  const streamingSessionActiveRef = useRef(false);

  useEffect(() => {
    latestContentRef.current = content;
  }, [content]);

  useEffect(() => {
    latestReasoningRef.current = reasoningText;
  }, [reasoningText]);

  useEffect(() => {
    if (!isStreaming) {
      streamingSessionActiveRef.current = false;
      chunkCountRef.current = 0;
      observedContentRef.current = content;
      observedReasoningRef.current = reasoningText;
      return;
    }

    if (!streamingSessionActiveRef.current) {
      streamingSessionActiveRef.current = true;
      chunkCountRef.current = 0;
      observedContentRef.current = content;
      observedReasoningRef.current = reasoningText;
      return;
    }

    if (content !== observedContentRef.current) {
      chunkCountRef.current += 1;
      observedContentRef.current = content;
    }
    if (reasoningText !== observedReasoningRef.current) {
      chunkCountRef.current += 1;
      observedReasoningRef.current = reasoningText;
    }
  }, [content, reasoningText, isStreaming]);

  useEffect(() => {
    if (!isStreaming) {
      startedAtRef.current = null;
      firstTokenAtRef.current = null;
      reasoningStartedAtRef.current = null;
      reasoningCompletedAtRef.current = null;
      previousSampleRef.current = null;
      // biome-ignore lint/nursery/useReactCompiler: starts and stops a wall-clock sampling session with its timers
      setPhaseElapsedMs(trustedDurationMilliseconds(0));
      setSmoothedSpeed(0);
      setTtftMs(null);
      setReasoningElapsedMs(null);
      setIsReasoningCompleted(false);
      setIsVisible(false);
      if (visibilityTimeoutRef.current !== null) {
        window.clearTimeout(visibilityTimeoutRef.current);
        visibilityTimeoutRef.current = null;
      }
      return;
    }

    const startTime = Date.now();
    const hasInitialOutput = latestContentRef.current.length > 0 || latestReasoningRef.current.length > 0;

    startedAtRef.current = startTime;
    firstTokenAtRef.current = hasInitialOutput ? startTime : null;
    if (latestReasoningRef.current.length > 0) {
      reasoningStartedAtRef.current = startTime;
      reasoningCompletedAtRef.current = latestContentRef.current.length > 0 ? startTime : null;
      setReasoningElapsedMs(trustedDurationMilliseconds(0));
      setIsReasoningCompleted(latestContentRef.current.length > 0);
    } else {
      reasoningStartedAtRef.current = null;
      reasoningCompletedAtRef.current = null;
      setReasoningElapsedMs(null);
      setIsReasoningCompleted(false);
    }
    setTtftMs(hasInitialOutput ? trustedDurationMilliseconds(0) : null);
    previousSampleRef.current = {
      timestamp: startTime,
      chunks: 0,
    };
    visibilityTimeoutRef.current = window.setTimeout(() => {
      setIsVisible(true);
    }, VISIBILITY_DELAY_MS);

    // lint: primitive-type-exempt - browser timer handle
    const intervalId = window.setInterval(() => {
      const now = Date.now();
      const startedAt = startedAtRef.current ?? now;
      const currentChunks = chunkCountRef.current;
      updateReasoningProgress({
        now,
        latestReasoningText: latestReasoningRef.current,
        latestContent: latestContentRef.current,
        reasoningStartedAtRef,
        reasoningCompletedAtRef,
        setReasoningElapsedMs,
        setIsReasoningCompleted,
      });

      const waitingFirstToken = updateFirstTokenAndElapsed({
        now,
        startedAt,
        currentChunks,
        firstTokenAtRef,
        previousSampleRef,
        setTtftMs,
        setPhaseElapsedMs,
        setSmoothedSpeed,
      });
      if (waitingFirstToken) {
        return;
      }

      updateSmoothedSpeed({
        now,
        currentChunks,
        previousSampleRef,
        setSmoothedSpeed,
      });
    }, UPDATE_INTERVAL_MS);

    return () => {
      window.clearInterval(intervalId);
      if (visibilityTimeoutRef.current !== null) {
        window.clearTimeout(visibilityTimeoutRef.current);
        visibilityTimeoutRef.current = null;
      }
    };
  }, [isStreaming]);

  const formattedSpeed = useMemo(() => {
    const safeSpeed = Number.isFinite(smoothedSpeed) ? smoothedSpeed : 0;
    return safeSpeed.toFixed(1);
  }, [smoothedSpeed]);

  return {
    phaseElapsedMs,
    ttftMs,
    reasoningElapsedMs,
    formattedSpeed,
    isVisible,
    hasFirstToken: ttftMs !== null,
    isReasoningCompleted,
  };
};

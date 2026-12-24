import { useCallback, useEffect, useMemo, useRef } from "react";
import { useSafeSearchParams } from "@/hooks/useSafeSearchParams";
import { buildSortedSearchParams, type ChatUrlParams, parseChatUrlParams, toWorkflowQueryValue } from "@/lib/chatUrl";

export const useChatUrlParams = () => {
  const [searchParams, setSearchParams] = useSafeSearchParams();
  const lastAppliedRef = useRef(searchParams.toString());

  const params = useMemo(() => parseChatUrlParams(searchParams), [searchParams]);

  useEffect(() => {
    lastAppliedRef.current = searchParams.toString();
  }, [searchParams]);

  useEffect(() => {
    const rawWorkflow = searchParams.get("workflow");
    if (!rawWorkflow || !params.workflow) {
      return;
    }

    let normalizedWorkflow: string;
    try {
      normalizedWorkflow = toWorkflowQueryValue(params.workflow);
    } catch {
      return;
    }

    if (rawWorkflow === normalizedWorkflow) {
      return;
    }

    const base = new URLSearchParams(searchParams);
    const next = buildSortedSearchParams(base, { ...params, workflow: params.workflow });
    const nextString = next.toString();
    if (nextString === searchParams.toString()) {
      return;
    }
    // biome-ignore lint/nursery/useReactCompiler: canonicalizes the URL through the router, which is an external system
    setSearchParams(next, { replace: true });
    lastAppliedRef.current = nextString;
  }, [params, searchParams, setSearchParams]);

  const applySearchParams = useCallback(
    (nextParams: URLSearchParams, options?: { replace?: boolean }) => {
      const nextString = nextParams.toString();
      const currentString = searchParams.toString();

      if (nextString === currentString || nextString === lastAppliedRef.current) {
        return;
      }

      setSearchParams(nextParams, {
        replace: options?.replace ?? true,
      });
      lastAppliedRef.current = nextString;
    },
    [searchParams, setSearchParams],
  );

  const setChatParams = useCallback(
    (nextParams: ChatUrlParams, options?: { replace?: boolean }) => {
      const next = buildSortedSearchParams(new URLSearchParams(), nextParams);
      applySearchParams(next, options);
    },
    [applySearchParams],
  );

  const mergeChatParams = useCallback(
    (partialParams: ChatUrlParams, options?: { replace?: boolean }) => {
      const combined: ChatUrlParams = {
        ...params,
        ...partialParams,
      };
      const cleaned: ChatUrlParams = {};
      for (const [key, value] of Object.entries(combined)) {
        if (value !== undefined) Object.assign(cleaned, { [key]: value });
      }
      const base = new URLSearchParams(searchParams);
      const next = buildSortedSearchParams(base, cleaned);
      applySearchParams(next, options);
    },
    [params, searchParams, applySearchParams],
  );

  const clearChatParams = useCallback(
    (keys: Array<keyof ChatUrlParams>, options?: { replace?: boolean }) => {
      if (keys.length === 0) {
        return;
      }

      const base = new URLSearchParams(searchParams);
      const next = { ...params };
      keys.forEach((key) => {
        delete next[key];
      });

      const sorted = buildSortedSearchParams(base, next);
      applySearchParams(sorted, options);
    },
    [params, searchParams, applySearchParams],
  );

  return {
    params,
    setChatParams,
    mergeChatParams,
    clearChatParams,
  };
};

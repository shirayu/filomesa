import type { QueryClient } from "@tanstack/react-query";
import { CACHE_KEYS } from "@/constants/cache";
import { parseRunningModels, type RunningModelsFrame } from "./runningModelsFrame";

const stripCr = (line: string) => (line.endsWith("\r") ? line.slice(0, -1) : line);

function processLines(lines: string[], dataLines: string[], onFrame: (frame: RunningModelsFrame) => void): void {
  for (const raw of lines) {
    const line = stripCr(raw);
    if (line === "") {
      if (dataLines.length > 0) {
        const payload = dataLines.join("\n");
        dataLines.length = 0;
        const next = parseRunningModels(payload);
        if (next !== null) onFrame(next);
      }
      continue;
    }
    if (line.startsWith("data:")) {
      dataLines.push(line.slice(5).trimStart());
    }
    // Ignore other SSE fields (event:, id:, retry:, comments)
  }
}

// invalidateQueries restarts an in-flight refetch, but reuses an in-flight initial fetch (no data
// yet), which may have been requested before the catalog changed. In that case run one bounded
// follow-up once the reused fetch settles so the query ends up with post-signal data.
export async function refreshModelsCatalog(queryClient: QueryClient, isActive: () => boolean): Promise<void> {
  const state = queryClient.getQueryState(CACHE_KEYS.MODELS);
  const reusesInitialFetch = state?.fetchStatus === "fetching" && state.data === undefined;
  await queryClient.invalidateQueries({ queryKey: CACHE_KEYS.MODELS });
  if (reusesInitialFetch && isActive()) {
    await queryClient.invalidateQueries({ queryKey: CACHE_KEYS.MODELS });
  }
}

export const isAbortError = (err: unknown): boolean =>
  (typeof DOMException !== "undefined" && err instanceof DOMException && err.name === "AbortError") ||
  (err instanceof Error && err.name === "AbortError");

export async function consumeStream(
  body: ReadableStream<Uint8Array>,
  onFrame: (frame: RunningModelsFrame) => void,
): Promise<void> {
  const reader = body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  const dataLines: string[] = [];

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const lines = buffer.split("\n");
    buffer = lines.pop() ?? "";
    processLines(lines, dataLines, onFrame);
  }
}

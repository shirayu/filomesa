import { extractStreamingError, StreamingError, StreamingProtocolError } from "./chatStream.errors";

const parseAndValidateChunk = (data: string): unknown => {
  const parsed = JSON.parse(data);
  const streamingError = extractStreamingError(parsed);

  if (streamingError) {
    throw streamingError;
  }

  return parsed;
};

const processDataLine = (data: string): unknown | null => {
  if (data === "[DONE]") {
    return null;
  }
  if (data === "") {
    return undefined;
  }

  try {
    return parseAndValidateChunk(data);
  } catch (parseError) {
    if (parseError instanceof StreamingError) {
      throw parseError;
    }
    if (parseError instanceof SyntaxError) {
      throw new StreamingProtocolError(parseError);
    }
    throw parseError;
  }
};

const extractDataFromLine = (line: string): string | null => {
  if (line.trim() === "") {
    return null;
  }
  if (!line.startsWith("data:")) {
    return null;
  }
  return line.slice("data:".length).trim();
};

export const parseSseLines = (lines: string[]): { parsedChunks: unknown[]; reachedDone: boolean } => {
  const parsedChunks: unknown[] = [];

  for (const line of lines) {
    const data = extractDataFromLine(line);
    if (data === null) {
      continue;
    }

    const parsed = processDataLine(data);
    if (parsed === null) {
      return { parsedChunks, reachedDone: true };
    }
    if (parsed !== undefined) {
      parsedChunks.push(parsed);
    }
  }

  return { parsedChunks, reachedDone: false };
};

async function* processStreamLines(reader: ReadableStreamDefaultReader<Uint8Array>) {
  const decoder = new TextDecoder();
  let pendingLine = "";

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;

    const chunk = decoder.decode(value, { stream: true });
    const combined = pendingLine + chunk;
    const lines = combined.split("\n");
    pendingLine = lines.pop() ?? "";

    for (const line of lines) {
      const { parsedChunks, reachedDone } = parseSseLines([line]);
      for (const parsedChunk of parsedChunks) {
        yield parsedChunk;
      }
      if (reachedDone) {
        return;
      }
    }
  }

  const tailResult = parseSseLines([pendingLine]);
  for (const parsedChunk of tailResult.parsedChunks) {
    yield parsedChunk;
  }
}

export async function* createAsyncIterable(stream: ReadableStream) {
  if (stream.locked) {
    throw new StreamingProtocolError(new Error("ReadableStream is already locked"));
  }

  const reader = stream.getReader();

  try {
    yield* processStreamLines(reader);
  } finally {
    reader.releaseLock();
  }
}

import { describe, expect, it } from "vitest";
import { EXTERNAL_API_ERROR_CODE } from "@/types/api/contracts.gen";
import { StreamingError, StreamingProtocolError } from "./chatStream.errors";
import { createAsyncIterable, parseSseLines } from "./chatStream.sse";

const createReadableStream = (...chunks: string[]): ReadableStream<Uint8Array> =>
  new ReadableStream({
    start(controller) {
      const encoder = new TextEncoder();
      for (const chunk of chunks) {
        controller.enqueue(encoder.encode(chunk));
      }
      controller.close();
    },
  });

describe("parseSseLines", () => {
  it("parses data lines into chunks", () => {
    const lines = ['data: {"choices":[{"delta":{"content":"Hello"}}]}', ""];
    const { parsedChunks, reachedDone } = parseSseLines(lines);
    expect(parsedChunks).toHaveLength(1);
    expect(reachedDone).toBe(false);
  });

  it("stops at [DONE] and sets reachedDone", () => {
    const lines = ['data: {"choices":[]}', "data: [DONE]", ""];
    const { parsedChunks, reachedDone } = parseSseLines(lines);
    expect(parsedChunks).toHaveLength(1);
    expect(reachedDone).toBe(true);
  });

  it("skips blank, comment, non-data, and empty data lines", () => {
    const lines = ["", ": keepalive", "event: ping", "data:", "data:   ", 'data: {"choices":[]}'];
    const { parsedChunks } = parseSseLines(lines);
    expect(parsedChunks).toHaveLength(1);
  });

  it("throws StreamingError when error chunk is encountered", () => {
    const lines = [
      `data: {"error":{"detail":"bad request","error_id":"11111111-1111-4111-8111-111111111111","error_code":"${EXTERNAL_API_ERROR_CODE.OPENAI_ERROR}","category":"externalApi","workflow_error_policy":null,"timestamp":"2026-01-01T00:00:00Z","context":{"status_code":400},"type":"api_error"}}`,
    ];
    expect(() => parseSseLines(lines)).toThrow(StreamingError);
  });

  it("propagates errorCode and context from error chunk", () => {
    const lines = [
      `data: {"error":{"detail":"System message must be at the beginning.","error_id":"11111111-1111-4111-8111-111111111111","error_code":"${EXTERNAL_API_ERROR_CODE.OPENAI_ERROR}","category":"externalApi","workflow_error_policy":null,"timestamp":"2026-01-01T00:00:00Z","context":{"status_code":400,"error_type":"invalid_request_error"},"type":"api_error"}}`,
    ];
    let thrown: StreamingError | null = null;
    try {
      parseSseLines(lines);
    } catch (e) {
      if (e instanceof StreamingError) thrown = e;
      else throw e;
    }
    expect(thrown).toBeInstanceOf(StreamingError);
    expect(thrown?.message).toBe("System message must be at the beginning.");
    expect(thrown?.response.error_code).toBe(EXTERNAL_API_ERROR_CODE.OPENAI_ERROR);
    expect(thrown?.response.context).toEqual({ status_code: 400, error_type: "invalid_request_error" });
  });

  it("throws a safe typed protocol error for malformed non-empty data", () => {
    const rawPayload = "client-secret-malformed-payload";

    expect(() => parseSseLines([`data: {${rawPayload}}`])).toThrow(StreamingProtocolError);

    let caught: unknown = null;
    try {
      parseSseLines([`data: {${rawPayload}}`]);
    } catch (error) {
      caught = error;
    }
    if (!(caught instanceof StreamingProtocolError)) {
      throw caught;
    }
    expect(caught).not.toBeInstanceOf(StreamingError);
    expect(caught.message).not.toContain(rawPayload);
    expect(caught.cause).toBeInstanceOf(SyntaxError);
  });

  it("parses JSON split across reader boundaries and releases the reader", async () => {
    const stream = createReadableStream('data: {"choices":[{"delta":{"content":', '"Hello"}}]}\n\ndata: [DONE]\n\n');
    const chunks: unknown[] = [];

    for await (const chunk of createAsyncIterable(stream)) {
      chunks.push(chunk);
    }

    expect(chunks).toEqual([{ choices: [{ delta: { content: "Hello" } }] }]);
    expect(stream.locked).toBe(false);
  });

  it("releases the reader when malformed data terminates iteration", async () => {
    const stream = createReadableStream("data: {not-json}\n\n");

    await expect(async () => {
      for await (const _chunk of createAsyncIterable(stream)) {
        // The malformed first event yields no chunks.
      }
    }).rejects.toBeInstanceOf(StreamingProtocolError);
    expect(stream.locked).toBe(false);
  });
});

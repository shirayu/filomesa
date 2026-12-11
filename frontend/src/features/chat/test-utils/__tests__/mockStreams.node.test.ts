import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { trustedTokenCount } from "@/types/semantic-types.gen";
import {
  createAbortableStreamGenerator,
  createErrorStreamGenerator,
  createMockProcessResults,
  createMockStreamChunk,
  createMockStreamGenerator,
  createStalledStreamGenerator,
} from "../mockStreams";

describe("Mock Stream Utilities", () => {
  describe("createMockStreamGenerator", () => {
    it("should yield chunks with content", async () => {
      const generator = createMockStreamGenerator(["Hello", " ", "World"]);

      const chunks = [];
      for await (const chunk of generator) {
        chunks.push(chunk);
      }

      expect(chunks).toHaveLength(3);
      expect(chunks[0].choices?.[0]?.delta?.content).toBe("Hello");
      expect(chunks[1].choices?.[0]?.delta?.content).toBe(" ");
      expect(chunks[2].choices?.[0]?.delta?.content).toBe("World");
    });

    it("should set finish_reason on last chunk", async () => {
      const generator = createMockStreamGenerator(["Hello", "World"]);

      const chunks = [];
      for await (const chunk of generator) {
        chunks.push(chunk);
      }

      expect(chunks[0].choices?.[0]?.finish_reason).toBe(null);
      expect(chunks[1].choices?.[0]?.finish_reason).toBe("stop");
    });

    it("should include model and usage in last chunk when generationData provided", async () => {
      const generator = createMockStreamGenerator(["Hello"], {
        generationData: {
          generation_request: { model: "gpt-4" },
          generation_result: {
            token_usage: {
              total_tokens: trustedTokenCount(20),
              prompt_tokens: trustedTokenCount(5),
              completion_tokens: trustedTokenCount(15),
            },
          },
        },
      });

      const chunks = [];
      for await (const chunk of generator) {
        chunks.push(chunk);
      }

      expect(chunks[0].model).toBe("gpt-4");
      expect(chunks[0].usage?.total_tokens).toBe(20);
    });

    it("should not include metadata if disabled", async () => {
      const generator = createMockStreamGenerator(["Hello"], {
        generationData: {
          generation_request: { model: "gpt-4" },
          generation_result: {
            token_usage: {
              total_tokens: trustedTokenCount(20),
              prompt_tokens: trustedTokenCount(5),
              completion_tokens: trustedTokenCount(15),
            },
          },
        },
        includeMetadataInLast: false,
      });

      const chunks = [];
      for await (const chunk of generator) {
        chunks.push(chunk);
      }

      expect(chunks[0].model).toBeUndefined();
      expect(chunks[0].usage).toBeUndefined();
    });
  });

  describe("createMockStreamChunk", () => {
    it("should create a chunk with content", () => {
      const chunk = createMockStreamChunk("Hello");

      expect(chunk.choices?.[0]?.delta?.content).toBe("Hello");
      expect(chunk.choices?.[0]?.finish_reason).toBe(null);
    });

    it("should support finish reason", () => {
      const chunk = createMockStreamChunk("Done", { finishReason: "stop" });

      expect(chunk.choices?.[0]?.finish_reason).toBe("stop");
    });

    it("should support generationData", () => {
      const chunk = createMockStreamChunk("Hello", {
        generationData: {
          generation_request: { model: "gpt-4" },
          generation_result: {
            token_usage: {
              total_tokens: trustedTokenCount(10),
              prompt_tokens: trustedTokenCount(4),
              completion_tokens: trustedTokenCount(6),
            },
          },
        },
      });

      expect(chunk.model).toBe("gpt-4");
      expect(chunk.usage?.total_tokens).toBe(10);
    });
  });

  describe("createErrorStreamGenerator", () => {
    it("should yield successful chunks before throwing", async () => {
      const error = new Error("Stream error");
      const generator = createErrorStreamGenerator(["Hello", "World"], error);

      const chunks = [];
      try {
        for await (const chunk of generator) {
          chunks.push(chunk);
        }
      } catch (error_) {
        expect(error_).toBe(error);
      }

      expect(chunks).toHaveLength(2);
      expect(chunks[0].choices?.[0]?.delta?.content).toBe("Hello");
      expect(chunks[1].choices?.[0]?.delta?.content).toBe("World");
    });
  });

  describe("createAbortableStreamGenerator", () => {
    it("should yield chunks normally if not aborted", async () => {
      const { generator } = createAbortableStreamGenerator(["Hello", "World"]);

      const chunks = [];
      for await (const chunk of generator) {
        chunks.push(chunk);
      }

      expect(chunks).toHaveLength(2);
    });

    it("should throw when aborted", async () => {
      const { generator, abort } = createAbortableStreamGenerator(["Hello", "World", "Test"]);

      const chunks = [];
      let error: Error | null = null;

      try {
        for await (const chunk of generator) {
          chunks.push(chunk);
          if (chunks.length === 1) {
            abort();
          }
        }
      } catch (error_) {
        if (error_ instanceof Error) error = error_;
        else throw error_;
      }

      expect(chunks).toHaveLength(1);
      expect(error?.message).toBe("Aborted");
    });
  });

  describe("createStalledStreamGenerator", () => {
    beforeEach(() => {
      vi.useFakeTimers();
    });

    afterEach(() => {
      vi.useRealTimers();
    });

    it("yields prefix chunks then stalls", async () => {
      const generator = createStalledStreamGenerator(["hello", "world"]);

      const first = await generator.next();
      expect(first.value).toEqual({ choices: [{ delta: { content: "hello" } }] });

      const second = await generator.next();
      expect(second.value).toEqual({ choices: [{ delta: { content: "world" } }] });

      let resolved = false;
      generator.next().then(() => {
        resolved = true;
      });
      await vi.advanceTimersByTimeAsync(100_000);
      expect(resolved).toBe(false);
    });

    it("uses 'partial' as the default prefix chunk", async () => {
      const generator = createStalledStreamGenerator();
      const first = await generator.next();
      expect(first.value).toEqual({ choices: [{ delta: { content: "partial" } }] });
    });

    it("stalls immediately when given an empty prefix", async () => {
      const generator = createStalledStreamGenerator([]);
      let resolved = false;
      generator.next().then(() => {
        resolved = true;
      });
      await vi.advanceTimersByTimeAsync(100_000);
      expect(resolved).toBe(false);
    });
  });

  describe("createMockProcessResults", () => {
    it("should create results for each chunk", () => {
      const results = createMockProcessResults(["Hello", "World"]);

      expect(results).toHaveLength(2);
      expect(results[0].content).toBe("Hello");
      expect(results[1].content).toBe("World");
    });

    it("should include generation_request in last result", () => {
      const results = createMockProcessResults(["Hello", "World"], {
        generation_request: { model: "gpt-4" },
        generation_result: {
          token_usage: {
            total_tokens: trustedTokenCount(15),
            prompt_tokens: trustedTokenCount(10),
            completion_tokens: trustedTokenCount(5),
          },
        },
      });

      expect(results[0].generation_request).toBeUndefined();
      expect(results[1].generation_request).toBeDefined();
      expect(results[1].generation_request?.model).toBe("gpt-4");
      expect(results[1].generation_result?.token_usage?.total_tokens).toBe(15);
    });
  });
});

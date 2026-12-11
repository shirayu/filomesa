import { beforeEach, describe, expect, it, vi } from "vitest";
import { trustedDurationMilliseconds } from "@/types/semantic-types.gen";

vi.mock("@/types/api/sdk.gen", () => ({
  chatCompletionsApiChatCompletionsPost: vi.fn(),
}));

import { EXTERNAL_API_ERROR_CODE } from "@/types/api/contracts.gen";
import { chatCompletionsApiChatCompletionsPost } from "@/types/api/sdk.gen";
import { AutomationExecutionError, executeStep, resetLlmTaskBudgets } from "./executor";
import { createStepInput } from "./executor.llm.fixtures";

const mockedChatCompletionsPost = vi.mocked(chatCompletionsApiChatCompletionsPost);

const createCompletionResponse = (data: unknown) => ({
  data,
  request: new Request("https://example.test/chat-completions"),
  response: new Response(),
});

const expectRejectedAutomationError = async (promise: Promise<unknown>): Promise<AutomationExecutionError> => {
  try {
    await promise;
  } catch (error) {
    expect(error).toBeInstanceOf(AutomationExecutionError);
    if (!(error instanceof AutomationExecutionError)) throw error;
    return error;
  }
  throw new Error("Expected promise to reject");
};

describe("executeStep llm_task", () => {
  beforeEach(() => {
    mockedChatCompletionsPost.mockReset();
    resetLlmTaskBudgets();
    vi.useRealTimers();
  });

  it("executes step.run.llm_task and stores result_text", async () => {
    mockedChatCompletionsPost.mockResolvedValue(
      createCompletionResponse({
        choices: [{ message: { content: "answer text" } }],
        usage: { total_tokens: 25 },
      }),
    );

    const input = createStepInput();
    const output = await executeStep(
      {
        type: "step.run.llm_task",
        params: {
          model: "gpt-4.1-mini",
          prompt_template: "Summarize mode={{vars.mode}}",
        },
      },
      input,
    );

    expect(output).toMatchObject({
      result: { result_text: "answer text" },
      control: "continue",
    });
    expect(mockedChatCompletionsPost).toHaveBeenCalledWith(
      expect.objectContaining({
        body: expect.objectContaining({
          model: "gpt-4.1-mini",
          messages: [
            { role: "system", content: "keep responses short" },
            { role: "user", content: "history" },
            { role: "user", content: "Summarize mode=strict" },
          ],
        }),
      }),
    );
  });

  it("resolves model from workflow template references", async () => {
    mockedChatCompletionsPost.mockResolvedValue(
      createCompletionResponse({
        choices: [{ message: { content: "answer text" } }],
        usage: { total_tokens: 25 },
      }),
    );

    await executeStep(
      {
        type: "step.run.llm_task",
        params: {
          model: "{{event.chat.selected_model}}",
          prompt_template: "Suggest a reply",
        },
      },
      createStepInput(),
    );

    expect(mockedChatCompletionsPost).toHaveBeenCalledWith(
      expect.objectContaining({
        body: expect.objectContaining({
          model: "gpt-4o-mini",
        }),
      }),
    );
  });

  it("returns continue when fallback=continue and llm call fails", async () => {
    mockedChatCompletionsPost.mockRejectedValue({
      detail: "provider unavailable",
      error_code: "error.externalApi.openaiError",
    });

    const output = await executeStep(
      {
        type: "step.run.llm_task",
        params: {
          model: "gpt-4.1-mini",
          prompt_template: "hello",
          fallback: "continue",
        },
      },
      createStepInput(),
    );

    expect(output).toMatchObject({ patch: {}, result: null, control: "continue" });
    expect(output.internal?.fallback_error).toBeInstanceOf(Error);
    if (output.internal?.fallback_error instanceof Error) {
      expect(output.internal.fallback_error.message).toContain("provider unavailable");
    }
  });

  it("returns stop_workflow when fallback=stop_workflow and llm call fails", async () => {
    mockedChatCompletionsPost.mockRejectedValue({
      detail: "provider unavailable",
      error_code: "error.provider.notFound",
    });

    const output = await executeStep(
      {
        type: "step.run.llm_task",
        params: {
          model: "gpt-4.1-mini",
          prompt_template: "hello",
          fallback: "stop_workflow",
        },
      },
      createStepInput(),
    );

    expect(output).toMatchObject({ patch: {}, result: null, control: "stop_workflow" });
    expect(output.internal?.fallback_error).toBeInstanceOf(Error);
    if (output.internal?.fallback_error instanceof Error) {
      expect(output.internal.fallback_error.message).toContain("provider unavailable");
    }
  });

  it("fallback overrides on_error: fallback=continue applies even when on_error policy exists", async () => {
    mockedChatCompletionsPost.mockRejectedValue({
      detail: "network error",
      error_code: "error.externalApi.openaiError",
    });

    const output = await executeStep(
      {
        type: "step.run.llm_task",
        params: {
          model: "gpt-4.1-mini",
          prompt_template: "hello",
          fallback: "continue",
          on_error: "stop_workflow",
        },
      },
      createStepInput(),
    );

    // fallback takes precedence over on_error; error is preserved in internal for trace logging
    expect(output).toMatchObject({ patch: {}, result: null, control: "continue" });
    expect(output.internal?.fallback_error).toBeInstanceOf(Error);
    if (output.internal?.fallback_error instanceof Error) {
      expect(output.internal.fallback_error.message).toContain("network error");
    }
  });

  it("throws timeout error when timeout_ms is exceeded", async () => {
    vi.useFakeTimers();
    mockedChatCompletionsPost.mockImplementation(({ signal }) => {
      return new Promise<never>((_, reject) => {
        signal?.addEventListener("abort", () => {
          const error = new Error("aborted");
          error.name = "AbortError";
          reject(error);
        });
      });
    });

    const promise = executeStep(
      {
        type: "step.run.llm_task",
        params: {
          model: "gpt-4.1-mini",
          prompt_template: "hello",
          timeout_ms: trustedDurationMilliseconds(10),
        },
      },
      createStepInput(),
    );
    const assertion = expect(promise).rejects.toThrow("step.run.llm_task timed out");

    await vi.advanceTimersByTimeAsync(10);
    await assertion;
  });

  it("fails when llm_call_budget is exceeded within the same run", async () => {
    mockedChatCompletionsPost.mockResolvedValue(
      createCompletionResponse({
        choices: [{ message: { content: "ok" } }],
        usage: { total_tokens: 10 },
      }),
    );

    const input = createStepInput({
      runtime: {
        now: "2026-04-08T00:00:00Z",
        timeout_ms: trustedDurationMilliseconds(100),
        max_tokens_budget: 1000,
        llm_call_budget: 1,
      },
    });

    await executeStep(
      {
        type: "step.run.llm_task",
        params: {
          model: "gpt-4.1-mini",
          prompt_template: "first",
        },
      },
      input,
    );

    await expect(
      executeStep(
        {
          type: "step.run.llm_task",
          params: {
            model: "gpt-4.1-mini",
            prompt_template: "second",
          },
        },
        input,
      ),
    ).rejects.toThrow("step.run.llm_task exceeded llm_call_budget");
  });

  it("counts failed llm API attempts against llm_call_budget", async () => {
    mockedChatCompletionsPost.mockRejectedValueOnce({
      detail: "temporary timeout",
      error_code: EXTERNAL_API_ERROR_CODE.OPENAI_TIMEOUT,
    });

    const input = createStepInput({
      runtime: {
        now: "2026-04-08T00:00:00Z",
        timeout_ms: trustedDurationMilliseconds(100),
        max_tokens_budget: 1000,
        llm_call_budget: 1,
      },
    });

    await expect(
      executeStep(
        {
          type: "step.run.llm_task",
          params: {
            model: "gpt-4.1-mini",
            prompt_template: "first",
          },
        },
        input,
      ),
    ).rejects.toThrow("temporary timeout");

    await expect(
      executeStep(
        {
          type: "step.run.llm_task",
          params: {
            model: "gpt-4.1-mini",
            prompt_template: "second",
          },
        },
        input,
      ),
    ).rejects.toThrow("step.run.llm_task exceeded llm_call_budget");
    expect(mockedChatCompletionsPost).toHaveBeenCalledTimes(1);
  });

  it("fails when max_tokens_budget is exceeded", async () => {
    mockedChatCompletionsPost.mockResolvedValue(
      createCompletionResponse({
        choices: [{ message: { content: "very large output" } }],
        usage: { total_tokens: 500 },
      }),
    );

    await expect(
      executeStep(
        {
          type: "step.run.llm_task",
          params: {
            model: "gpt-4.1-mini",
            prompt_template: "hello",
          },
        },
        createStepInput({
          runtime: {
            now: "2026-04-08T00:00:00Z",
            timeout_ms: trustedDurationMilliseconds(100),
            max_tokens_budget: 100,
            llm_call_budget: 1,
          },
        }),
      ),
    ).rejects.toThrow("step.run.llm_task exceeded max_tokens_budget");
  });

  it("throws AutomationExecutionError when fallback is omitted", async () => {
    mockedChatCompletionsPost.mockRejectedValue({
      detail: "bad provider",
      error_code: "error.provider.notFound",
    });

    await expect(
      executeStep(
        {
          type: "step.run.llm_task",
          params: {
            model: "missing/model",
            prompt_template: "hello",
          },
        },
        createStepInput(),
      ),
    ).rejects.toBeInstanceOf(AutomationExecutionError);
  });

  it("fails when fallback is invalid", async () => {
    await expect(
      executeStep(
        {
          type: "step.run.llm_task",
          params: {
            model: "gpt-4.1-mini",
            prompt_template: "hello",
            fallback: "fail",
          },
        },
        createStepInput(),
      ),
    ).rejects.toThrow("step.run.llm_task fallback must be continue or stop_workflow");

    await expect(
      executeStep(
        {
          type: "step.run.llm_task",
          params: {
            model: "gpt-4.1-mini",
            prompt_template: "hello",
            fallback: 123,
          },
        },
        createStepInput(),
      ),
    ).rejects.toThrow("step.run.llm_task fallback must be continue or stop_workflow");
  });

  it("fails when API response has invalid format", async () => {
    mockedChatCompletionsPost.mockResolvedValue(
      createCompletionResponse({
        // missing choices
      }),
    );

    const error = await expectRejectedAutomationError(
      executeStep(
        {
          type: "step.run.llm_task",
          params: {
            model: "gpt-4.1-mini",
            prompt_template: "hello",
          },
        },
        createStepInput(),
      ),
    );

    expect(error.message).toBe("step.run.llm_task returned invalid response");
    expect(error.errorResponse.error_code).toBe(EXTERNAL_API_ERROR_CODE.OPENAI_ERROR);
    expect(error.errorResponse.category).toBe("externalApi");
  });

  it("fails when API response content is empty or malformed", async () => {
    mockedChatCompletionsPost.mockResolvedValue(
      createCompletionResponse({
        choices: [
          {
            // missing message
          },
        ],
      }),
    );

    const error = await expectRejectedAutomationError(
      executeStep(
        {
          type: "step.run.llm_task",
          params: {
            model: "gpt-4.1-mini",
            prompt_template: "hello",
          },
        },
        createStepInput(),
      ),
    );

    expect(error.message).toBe("step.run.llm_task returned empty content");
    expect(error.errorResponse.error_code).toBe(EXTERNAL_API_ERROR_CODE.OPENAI_ERROR);
    expect(error.errorResponse.category).toBe("externalApi");
  });

  it("normalizes general API errors to externalApi code", async () => {
    mockedChatCompletionsPost.mockRejectedValue(new Error("some generic error"));

    await expect(
      executeStep(
        {
          type: "step.run.llm_task",
          params: {
            model: "gpt-4.1-mini",
            prompt_template: "hello",
          },
        },
        createStepInput(),
      ),
    ).rejects.toThrow("some generic error");
  });

  it("normalizes externalApi error codes explicitly", async () => {
    mockedChatCompletionsPost.mockRejectedValue({
      detail: "rate limit",
      error_code: EXTERNAL_API_ERROR_CODE.OPENAI_RATE_LIMIT,
      context: "not-an-object",
    });

    await expect(
      executeStep(
        {
          type: "step.run.llm_task",
          params: {
            model: "gpt-4.1-mini",
            prompt_template: "hello",
          },
        },
        createStepInput(),
      ),
    ).rejects.toThrow("rate limit");
  });
});

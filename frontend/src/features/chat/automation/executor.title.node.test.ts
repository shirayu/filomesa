import { describe, expect, it } from "vitest";
import { buildWorkflowId } from "@/test/utils/semantic-type-builders";
import { trustedDurationMilliseconds, trustedWorkflowRunId } from "@/types/semantic-types.gen";
import { applyStepPatch } from "./executor.patch";
import { executeSetTitleOverrideStep } from "./executor.title";
import type { StepInput } from "./types";

const input: StepInput = {
  workflow: {
    id: buildWorkflowId("title-override-test"),
    name: "title override test",
    run_id: trustedWorkflowRunId("title-override-run"),
    trigger: "trigger.chat.before_stream_start",
  },
  event: { chat: {}, request: {} },
  vars: {},
  step_result: null,
  runtime: {
    now: "2026-02-23T00:30:00+02:00",
    timeout_ms: trustedDurationMilliseconds(1000),
    max_tokens_budget: 100,
    llm_call_budget: 1,
  },
};

describe("step.set.title_override", () => {
  it("expands the runtime clock's UTC date and returns it as a patch", () => {
    const output = executeSetTitleOverrideStep({ title_format: "Translation {date}" }, input);

    expect(output.patch.title_override).toBe("Translation 2026-02-22");
    expect(applyStepPatch(input, output).event.title_override).toBe("Translation 2026-02-22");
  });

  it("rejects empty formats and tokens other than date", () => {
    expect(() => executeSetTitleOverrideStep({ title_format: "  " }, input)).toThrow(
      "step.set.title_override requires non-empty 'title_format'",
    );
    expect(() => executeSetTitleOverrideStep({ title_format: "Title {model}" }, input)).toThrow(
      "step step.set.title_override supports only the '{date}' token",
    );
  });
});

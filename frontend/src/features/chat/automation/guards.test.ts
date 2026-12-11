import { beforeEach, describe, expect, it, vi } from "vitest";
import { buildWorkflowId } from "@/test/utils/semantic-type-builders";
import { trustedWorkflowRunId } from "@/types/semantic-types.gen";
import { AutomationExecutionError } from "./executor.errors";
import { createAutomationGuardStore } from "./guards";

const WORKFLOW_1 = buildWorkflowId("00000000-0000-4000-8000-000000000101");
const WORKFLOW_2 = buildWorkflowId("00000000-0000-4000-8000-000000000102");
const WF_1 = buildWorkflowId("00000000-0000-4000-8000-000000000103");
const WF_2 = buildWorkflowId("00000000-0000-4000-8000-000000000104");
const RUN_1 = trustedWorkflowRunId("run-1");
const RUN_2 = trustedWorkflowRunId("run-2");

describe("evaluateMaxRunsGuard", () => {
  let store = createAutomationGuardStore();
  beforeEach(() => {
    store = createAutomationGuardStore();
  });

  it("allows executions through max_runs and stops afterwards", () => {
    expect(store.evaluateMaxRuns(WORKFLOW_1, RUN_1, 3)).toEqual({
      allowed: true,
      control: "continue",
    });
    expect(store.evaluateMaxRuns(WORKFLOW_1, RUN_1, 3)).toEqual({
      allowed: true,
      control: "continue",
    });
    expect(store.evaluateMaxRuns(WORKFLOW_1, RUN_1, 3)).toEqual({
      allowed: true,
      control: "continue",
    });
    expect(store.evaluateMaxRuns(WORKFLOW_1, RUN_1, 3)).toEqual({
      allowed: false,
      control: "stop_workflow",
    });
  });

  it("keeps counters isolated per workflow_id", () => {
    expect(store.evaluateMaxRuns(WORKFLOW_1, RUN_1, 1)).toEqual({
      allowed: true,
      control: "continue",
    });
    expect(store.evaluateMaxRuns(WORKFLOW_2, RUN_1, 1)).toEqual({
      allowed: true,
      control: "continue",
    });
  });

  it("keeps counters isolated per run_id", () => {
    expect(store.evaluateMaxRuns(WORKFLOW_1, RUN_1, 1)).toEqual({
      allowed: true,
      control: "continue",
    });
    expect(store.evaluateMaxRuns(WORKFLOW_1, RUN_2, 1)).toEqual({
      allowed: true,
      control: "continue",
    });
  });

  it("throws validation error when max_runs is zero or negative", () => {
    expect(() => store.evaluateMaxRuns(WORKFLOW_1, RUN_1, 0)).toThrow(AutomationExecutionError);
    expect(() => store.evaluateMaxRuns(WORKFLOW_1, RUN_1, -1)).toThrow(
      "step.guard.max_runs requires positive integer 'max_runs'",
    );
  });
});

describe("evaluateCooldownGuard", () => {
  let store = createAutomationGuardStore();
  beforeEach(() => {
    store = createAutomationGuardStore();
    vi.useRealTimers();
  });

  it("allows first activation", () => {
    expect(store.evaluateCooldown(WORKFLOW_1, 1000)).toEqual({
      allowed: true,
      control: "continue",
    });
  });

  it("blocks second activation within cooldown window", () => {
    vi.useFakeTimers();
    vi.setSystemTime(0);
    store.evaluateCooldown(WORKFLOW_1, 1000);
    vi.setSystemTime(500);
    expect(store.evaluateCooldown(WORKFLOW_1, 1000)).toEqual({
      allowed: false,
      control: "stop_workflow",
    });
  });

  it("allows activation after cooldown expires", () => {
    vi.useFakeTimers();
    vi.setSystemTime(0);
    store.evaluateCooldown(WORKFLOW_1, 1000);
    vi.setSystemTime(1000);
    expect(store.evaluateCooldown(WORKFLOW_1, 1000)).toEqual({
      allowed: true,
      control: "continue",
    });
  });

  it("keeps cooldown isolated per workflow_id", () => {
    vi.useFakeTimers();
    vi.setSystemTime(0);
    store.evaluateCooldown(WORKFLOW_1, 1000);
    vi.setSystemTime(500);
    expect(store.evaluateCooldown(WORKFLOW_2, 1000)).toEqual({
      allowed: true,
      control: "continue",
    });
  });

  it("throws validation error when cooldown_ms is zero or negative", () => {
    expect(() => store.evaluateCooldown(WORKFLOW_1, 0)).toThrow(AutomationExecutionError);
    expect(() => store.evaluateCooldown(WORKFLOW_1, -1)).toThrow(
      "step.guard.cooldown requires positive integer 'cooldown_ms'",
    );
  });

  it("resets cooldown state on reset()", () => {
    vi.useFakeTimers();
    vi.setSystemTime(0);
    store.evaluateCooldown(WORKFLOW_1, 1000);
    store.reset();
    expect(store.evaluateCooldown(WORKFLOW_1, 1000)).toEqual({
      allowed: true,
      control: "continue",
    });
  });
});

describe("evaluateSessionRunLimit", () => {
  it("allows executions below the limit", () => {
    const store = createAutomationGuardStore();
    for (let i = 0; i < 50; i++) {
      expect(store.evaluateSessionRunLimit(WF_1)).toEqual({ allowed: true, control: "continue" });
      store.incrementSessionRunCount(WF_1);
    }
  });

  it("blocks once the limit is reached", () => {
    const store = createAutomationGuardStore();
    for (let i = 0; i < 50; i++) {
      store.incrementSessionRunCount(WF_1);
    }
    expect(store.evaluateSessionRunLimit(WF_1)).toEqual({ allowed: false, control: "stop_workflow" });
  });

  it("keeps counters isolated per workflowId", () => {
    const store = createAutomationGuardStore();
    for (let i = 0; i < 50; i++) {
      store.incrementSessionRunCount(WF_1);
    }
    expect(store.evaluateSessionRunLimit(WF_2)).toEqual({ allowed: true, control: "continue" });
  });

  it("clearSession() resets the counter for the given workflowId", () => {
    const store = createAutomationGuardStore();
    for (let i = 0; i < 50; i++) {
      store.incrementSessionRunCount(WF_1);
    }
    store.clearSession(WF_1);
    expect(store.evaluateSessionRunLimit(WF_1)).toEqual({ allowed: true, control: "continue" });
  });

  it("clearSession() does not affect other workflowIds", () => {
    const store = createAutomationGuardStore();
    for (let i = 0; i < 50; i++) {
      store.incrementSessionRunCount(WF_1);
      store.incrementSessionRunCount(WF_2);
    }
    store.clearSession(WF_1);
    expect(store.evaluateSessionRunLimit(WF_2)).toEqual({ allowed: false, control: "stop_workflow" });
  });

  it("reset() clears session counters", () => {
    const store = createAutomationGuardStore();
    for (let i = 0; i < 50; i++) {
      store.incrementSessionRunCount(WF_1);
    }
    store.reset();
    expect(store.evaluateSessionRunLimit(WF_1)).toEqual({ allowed: true, control: "continue" });
  });
});

describe("createAutomationGuardStore - clear() vs reset()", () => {
  it("clear() preserves cooldown while removing maxRuns counter", () => {
    vi.useFakeTimers();
    vi.setSystemTime(0);
    const store = createAutomationGuardStore();

    store.evaluateCooldown(WF_1, 1000);
    store.evaluateMaxRuns(WF_1, RUN_1, 5);

    store.clear(WF_1, RUN_1);

    // cooldown persists after clear()
    vi.setSystemTime(500);
    expect(store.evaluateCooldown(WF_1, 1000)).toEqual({
      allowed: false,
      control: "stop_workflow",
    });

    // maxRuns counter is reset by clear(), so it starts from 1 again
    expect(store.evaluateMaxRuns(WF_1, RUN_1, 5)).toEqual({
      allowed: true,
      control: "continue",
    });
  });

  it("reset() clears both cooldown and maxRuns counter", () => {
    vi.useFakeTimers();
    vi.setSystemTime(0);
    const store = createAutomationGuardStore();

    store.evaluateCooldown(WF_1, 1000);
    store.evaluateMaxRuns(WF_1, RUN_1, 1);

    store.reset();

    // cooldown is also cleared by reset()
    expect(store.evaluateCooldown(WF_1, 1000)).toEqual({
      allowed: true,
      control: "continue",
    });

    // maxRuns counter is also cleared by reset()
    expect(store.evaluateMaxRuns(WF_1, RUN_1, 1)).toEqual({
      allowed: true,
      control: "continue",
    });
  });
});

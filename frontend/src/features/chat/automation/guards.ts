import type { WorkflowId, WorkflowRunId } from "@/types/semantic-types.gen";
import { createExecutionError } from "./executor.errors";
import type { StepControl } from "./types";

export interface GuardResult {
  allowed: boolean;
  control: Exclude<StepControl, "fail">;
}

export interface AutomationGuardStore {
  evaluateMaxRuns: (workflowId: WorkflowId, runId: WorkflowRunId, maxRuns: number) => GuardResult;
  evaluateCooldown: (workflowId: WorkflowId, cooldownMs: number) => GuardResult;
  evaluateSessionRunLimit: (workflowId: WorkflowId) => GuardResult;
  incrementSessionRunCount: (workflowId: WorkflowId) => void;
  clearSession: (workflowId: WorkflowId) => void;
  clear: (workflowId: WorkflowId, runId: WorkflowRunId) => void;
  reset: () => void;
}

const GUARD_COOLDOWN_POSITIVE_INTEGER_ERROR = "step.guard.cooldown requires positive integer 'cooldown_ms'";

const GUARD_MAX_RUNS_POSITIVE_INTEGER_ERROR = "step.guard.max_runs requires positive integer 'max_runs'";

const WORKFLOW_SESSION_RUN_LIMIT = 50;

export const createAutomationGuardStore = (): AutomationGuardStore => {
  const maxRunsCounters = new Map<string, number>();
  const cooldownLastActivated = new Map<string, number>();
  const sessionRunCounters = new Map<string, number>();
  const toCounterKey = (workflowId: WorkflowId, runId: WorkflowRunId): string => `${workflowId}:${runId}`;
  return {
    evaluateMaxRuns(workflowId, runId, maxRuns) {
      if (!Number.isInteger(maxRuns) || maxRuns <= 0) {
        throw createExecutionError(GUARD_MAX_RUNS_POSITIVE_INTEGER_ERROR, {
          field: "max_runs",
          max_runs: maxRuns,
        });
      }
      const key = toCounterKey(workflowId, runId);
      const nextRunCount = (maxRunsCounters.get(key) ?? 0) + 1;
      maxRunsCounters.set(key, nextRunCount);
      if (nextRunCount <= maxRuns) {
        return { allowed: true, control: "continue" };
      }
      return { allowed: false, control: "stop_workflow" };
    },
    evaluateCooldown(workflowId, cooldownMs) {
      if (!Number.isInteger(cooldownMs) || cooldownMs <= 0) {
        throw createExecutionError(GUARD_COOLDOWN_POSITIVE_INTEGER_ERROR, {
          field: "cooldown_ms",
          cooldown_ms: cooldownMs,
        });
      }
      const now = Date.now();
      const lastActivated = cooldownLastActivated.get(workflowId);
      if (lastActivated !== undefined && now - lastActivated < cooldownMs) {
        return { allowed: false, control: "stop_workflow" };
      }
      cooldownLastActivated.set(workflowId, now);
      return { allowed: true, control: "continue" };
    },
    evaluateSessionRunLimit(workflowId) {
      const count = sessionRunCounters.get(workflowId) ?? 0;
      if (count >= WORKFLOW_SESSION_RUN_LIMIT) {
        return { allowed: false, control: "stop_workflow" };
      }
      return { allowed: true, control: "continue" };
    },
    incrementSessionRunCount(workflowId) {
      sessionRunCounters.set(workflowId, (sessionRunCounters.get(workflowId) ?? 0) + 1);
    },
    clearSession(workflowId) {
      sessionRunCounters.delete(workflowId);
    },
    clear(workflowId, runId) {
      maxRunsCounters.delete(toCounterKey(workflowId, runId));
    },
    reset() {
      maxRunsCounters.clear();
      cooldownLastActivated.clear();
      sessionRunCounters.clear();
    },
  };
};

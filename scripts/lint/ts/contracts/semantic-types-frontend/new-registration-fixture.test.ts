import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { runCheck } from "./check-semantic-types-frontend";
import { setupTestRoot, teardownTestRoot } from "./test-helpers";

const newRegistrationPolicy = path.join(
  path.dirname(fileURLToPath(import.meta.url)),
  "../../../../../tests/fixtures/semantic_types/new_registration_policy.json",
);

describe("semantic identifier frontend scanner: new registration fixture contract", () => {
  let root: string;

  beforeEach(() => {
    root = setupTestRoot();
    fs.copyFileSync(newRegistrationPolicy, path.join(root, "config/policy/semantic-types.json"));
  });

  afterEach(() => {
    teardownTestRoot(root);
  });

  it("rejects primitive workflow IDs and unit matcher fields while retaining controls", () => {
    fs.writeFileSync(
      path.join(root, "frontend/src/sample.ts"),
      [
        "const runId: string = 'run';",
        "const stepId: string = 'step';",
        "const interactionId: string = 'interaction';",
        "const recordOlderThanSeconds: number = 1;",
        "const sessionExpireSeconds: number = 1;",
        "const timeToFirstTokenMs: number = 1;",
        "const minimumRetryAfterMs: number = 1;",
        "const timeoutMs: number = 1;",
        "const loadingElapsedMs: number = 1;",
        "const unrelatedSeconds: number = 1;",
        "const deadlineMs: number = 1;",
        "void runId; void stepId; void interactionId;",
        "void recordOlderThanSeconds; void sessionExpireSeconds;",
        "void timeToFirstTokenMs; void minimumRetryAfterMs; void timeoutMs; void loadingElapsedMs;",
        "void unrelatedSeconds; void deadlineMs;",
      ].join("\n"),
    );

    expect(runCheck(root).map((issue) => issue.message)).toEqual([
      'SEMTYP002: "runId" must use WorkflowRunId, found string',
      'SEMTYP002: "stepId" must use WorkflowStepId, found string',
      'SEMTYP002: "interactionId" must use WorkflowInteractionId, found string',
      'SEMTYP002: "recordOlderThanSeconds" must use DurationSeconds, found number',
      'SEMTYP002: "sessionExpireSeconds" must use DurationSeconds, found number',
      'SEMTYP002: "timeToFirstTokenMs" must use DurationMilliseconds, found number',
      'SEMTYP002: "minimumRetryAfterMs" must use DurationMilliseconds, found number',
      'SEMTYP002: "timeoutMs" must use DurationMilliseconds, found number',
      'SEMTYP002: "loadingElapsedMs" must use DurationMilliseconds, found number',
    ]);
  });
});

import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { runCheck } from "./check-temporary-chat-export-deadline";

describe("check-temporary-chat-export-deadline", () => {
  let rootDir: string;
  let sourcePath: string;

  beforeEach(() => {
    rootDir = fs.mkdtempSync(path.join(os.tmpdir(), "temporary-chat-export-deadline-"));
    sourcePath = path.join(rootDir, "frontend/src/features/chat/sessions/temporaryChatExport.ts");
    fs.mkdirSync(path.dirname(sourcePath), { recursive: true });
  });

  afterEach(() => {
    fs.rmSync(rootDir, { recursive: true, force: true });
  });

  const sourceWith = (
    options: { signal?: string; callback?: string; delay?: string; cleanup?: string; deadline?: string } = {},
  ): string => {
    const {
      signal = "controller.signal",
      callback = "controller.abort()",
      delay = "TEMPORARY_CHAT_EXPORT_DEADLINE_MS",
      cleanup = "timeoutId",
      deadline = "120_000",
    } = options;
    const signalOption = signal ? `signal: ${signal}` : 'parseAs: "blob"';
    return `
const TEMPORARY_CHAT_EXPORT_DEADLINE_MS = ${deadline};
const controller = new AbortController();
const otherController = new AbortController();
const timeoutId = setTimeout(() => { ${callback}; }, ${delay});
clearTimeout(${cleanup});
exportTemporaryChatApiSessionsExportTempPost({ ${signalOption} });
`;
  };

  it("allows a finite deadline signal on the production SDK caller", () => {
    fs.writeFileSync(sourcePath, sourceWith());
    expect(runCheck(rootDir)).toEqual([]);
  });

  it("flags the production SDK caller when its deadline signal is missing", () => {
    fs.writeFileSync(sourcePath, sourceWith({ signal: "" }));
    expect(runCheck(rootDir).map((issue) => issue.message)).toEqual([
      "Temporary chat export SDK call must pass the AbortController controlled by its deadline timer.",
    ]);
  });

  it("flags a missing or non-positive deadline", () => {
    fs.writeFileSync(sourcePath, sourceWith({ deadline: "0" }));
    expect(
      runCheck(rootDir).some((issue) => issue.message.includes("positive TEMPORARY_CHAT_EXPORT_DEADLINE_MS")),
    ).toBe(true);
  });

  it("flags a timer callback that does not abort the signal controller", () => {
    fs.writeFileSync(sourcePath, sourceWith({ callback: "void 0" }));
    expect(runCheck(rootDir).map((issue) => issue.message)).toContain(
      "Temporary chat export SDK call must pass the AbortController controlled by its deadline timer.",
    );
  });

  it("flags a signal from a different AbortController", () => {
    fs.writeFileSync(sourcePath, sourceWith({ signal: "otherController.signal" }));
    expect(runCheck(rootDir).map((issue) => issue.message)).toContain(
      "Temporary chat export SDK call must pass the AbortController controlled by its deadline timer.",
    );
  });

  it("flags a timer that does not use the deadline constant", () => {
    fs.writeFileSync(sourcePath, sourceWith({ delay: "1" }));
    expect(runCheck(rootDir).map((issue) => issue.message)).toContain(
      "Temporary chat export SDK call must pass the AbortController controlled by its deadline timer.",
    );
  });

  it("flags cleanup of a different timer", () => {
    fs.writeFileSync(sourcePath, sourceWith({ cleanup: "otherTimerId" }));
    expect(runCheck(rootDir).map((issue) => issue.message)).toContain(
      "Temporary chat export must define a positive TEMPORARY_CHAT_EXPORT_DEADLINE_MS and clear its deadline timer.",
    );
  });
});

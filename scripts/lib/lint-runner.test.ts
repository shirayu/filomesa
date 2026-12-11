import { pathToFileURL } from "node:url";
import { afterEach, describe, expect, it } from "vitest";
import { isCli } from "./lint-runner";

describe("isCli", () => {
  const originalArgv = [...process.argv];

  afterEach(() => {
    process.argv.length = 0;
    process.argv.push(...originalArgv);
  });

  it("returns false when no argv entry identifies the running script", () => {
    process.argv.length = 1;

    expect(isCli(import.meta.url)).toBe(false);
  });

  it("matches the current script path against import.meta.url", () => {
    process.argv[1] = new URL(import.meta.url).pathname;

    expect(isCli(import.meta.url)).toBe(true);
  });

  it("returns false when argv identifies a different script", () => {
    process.argv[1] = "/tmp/other-script.ts";

    expect(isCli(pathToFileURL("/tmp/lint-runner.test.ts").href)).toBe(false);
  });
});

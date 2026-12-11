import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { afterEach, describe, expect, it } from "vitest";
import { runCheck } from "./check-forbidden-process-execution";

const temporaryDirectories: string[] = [];
const FORBIDDEN_APIS = ["exec", "execSync", "execFile", "execFileSync", "spawn", "spawnSync", "fork"];

const createProject = (source: string, relativePath = "sample.ts"): string => {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), "forbidden-process-execution-"));
  const filePath = path.join(root, relativePath);
  fs.mkdirSync(path.dirname(filePath), { recursive: true });
  fs.writeFileSync(filePath, source, "utf8");
  temporaryDirectories.push(root);
  return root;
};

describe("check-forbidden-process-execution", () => {
  afterEach(() => {
    for (const directory of temporaryDirectories) fs.rmSync(directory, { recursive: true, force: true });
    temporaryDirectories.length = 0;
  });

  it.each(FORBIDDEN_APIS)("flags named import calls for %s", (apiName) => {
    const root = createProject(`import { ${apiName} } from "node:child_process";\n${apiName}("fixture");\n`);

    expect(runCheck(root)).toEqual([
      expect.objectContaining({
        line: 2,
        message: `External process execution via child_process.${apiName}() is forbidden.`,
      }),
    ]);
  });

  it("flags every API through a namespace import", () => {
    const root = createProject(
      `import * as childProcess from "child_process";\n${FORBIDDEN_APIS.map((api) => `childProcess.${api}("fixture");`).join("\n")}\n`,
    );

    expect(runCheck(root)).toHaveLength(FORBIDDEN_APIS.length);
    expect(runCheck(root).map(({ message }) => message)).toEqual(
      FORBIDDEN_APIS.map((api) => `External process execution via child_process.${api}() is forbidden.`),
    );
  });

  it("flags aliases from named and namespace imports", () => {
    const root = createProject(`
import { spawnSync as runProcess } from "node:child_process";
import * as cp from "node:child_process";
runProcess("fixture");
cp.execFile("fixture");
`);

    expect(runCheck(root)).toHaveLength(2);
    expect(runCheck(root).map(({ message }) => message)).toEqual([
      "External process execution via child_process.spawnSync() is forbidden.",
      "External process execution via child_process.execFile() is forbidden.",
    ]);
  });

  it("flags require bindings and direct require member calls", () => {
    const root = createProject(`
const childProcess = require("node:child_process");
const { execFile: runFile } = require("child_process");
childProcess.fork("fixture");
runFile("fixture");
require("node:child_process").execSync("fixture");
`);

    expect(runCheck(root)).toHaveLength(3);
    expect(runCheck(root).map(({ message }) => message)).toEqual([
      "External process execution via child_process.fork() is forbidden.",
      "External process execution via child_process.execFile() is forbidden.",
      "External process execution via child_process.execSync() is forbidden.",
    ]);
  });

  it("flags dynamic import bindings and direct dynamic import member calls", () => {
    const root = createProject(`
const childProcess = await import("node:child_process");
const { spawn: runSpawn } = await import("child_process");
childProcess.exec("fixture");
runSpawn("fixture");
import("node:child_process").execFileSync("fixture");
`);

    expect(runCheck(root)).toHaveLength(3);
    expect(runCheck(root).map(({ message }) => message)).toEqual([
      "External process execution via child_process.exec() is forbidden.",
      "External process execution via child_process.spawn() is forbidden.",
      "External process execution via child_process.execFileSync() is forbidden.",
    ]);
  });

  it("does not flag comments, strings, unrelated modules, or local functions", () => {
    const root = createProject(`
// import { exec } from "node:child_process"; exec("comment");
const documentation = "child_process.spawnSync(\\"string\\")";
import { exec } from "safe-module";
function localExec() { return exec("safe"); }
`);

    expect(runCheck(root)).toEqual([]);
  });

  it("does not allow a path-based exemption for process execution", () => {
    const root = createProject(
      `import { fork } from "node:child_process";\nfork("fixture");\n`,
      "tests/subprocess_e2e/fixture.ts",
    );

    expect(runCheck(root)).toHaveLength(1);
  });
});

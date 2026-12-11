import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { runCheck } from "./check-usestate-in-callback-deps";

describe("check-usestate-in-callback-deps", () => {
  let testDir: string;
  let srcDir: string;

  const write = (name: string, content: string) => {
    const file = path.join(srcDir, name);
    fs.mkdirSync(path.dirname(file), { recursive: true });
    fs.writeFileSync(file, content);
  };

  beforeEach(() => {
    testDir = fs.mkdtempSync(path.join(os.tmpdir(), "test-usestate-callback-"));
    srcDir = path.join(testDir, "frontend", "src");
    fs.mkdirSync(srcDir, { recursive: true });
  });
  afterEach(() => fs.rmSync(testDir, { recursive: true, force: true }));

  it("flags useCallback with useState dep whose result is in useEffect deps", () => {
    write(
      "bad.ts",
      `
import { useCallback, useEffect, useState } from "react";
const useHook = () => {
  const [isOpen, setIsOpen] = useState(false);
  const handleToggle = useCallback(() => {
    setIsOpen(!isOpen);
  }, [isOpen]);
  useEffect(() => {
    register(handleToggle);
  }, [handleToggle]);
};
`,
    );
    const issues = runCheck(testDir);
    expect(issues).toHaveLength(1);
    expect(issues[0].message).toContain("handleToggle");
    expect(issues[0].message).toContain("isOpen");
  });

  it("passes when useCallback deps contain no useState values", () => {
    write(
      "good-no-state-dep.ts",
      `
import { useCallback, useEffect } from "react";
const useHook = (onRegister: (fn: () => void) => void) => {
  const handleToggle = useCallback(() => {
    console.log("toggle");
  }, []);
  useEffect(() => {
    onRegister(handleToggle);
  }, [handleToggle, onRegister]);
};
`,
    );
    expect(runCheck(testDir)).toHaveLength(0);
  });

  it("passes when useCallback with useState dep is NOT in any useEffect deps", () => {
    write(
      "good-not-in-effect.ts",
      `
import { useCallback, useState } from "react";
const useHook = () => {
  const [isOpen, setIsOpen] = useState(false);
  const handleToggle = useCallback(() => {
    setIsOpen(!isOpen);
  }, [isOpen]);
  return handleToggle;
};
`,
    );
    expect(runCheck(testDir)).toHaveLength(0);
  });

  it("passes when suppressed with ignore comment", () => {
    write(
      "suppressed.ts",
      `
import { useCallback, useEffect, useState } from "react";
const useHook = () => {
  const [isOpen, setIsOpen] = useState(false);
  // lint-ignore: usestate-in-callback-deps
  const handleToggle = useCallback(() => {
    setIsOpen(!isOpen);
  }, [isOpen]);
  useEffect(() => {
    register(handleToggle);
  }, [handleToggle]);
};
`,
    );
    expect(runCheck(testDir)).toHaveLength(0);
  });

  it("passes for the fixed pattern: read state via ref, no state in deps", () => {
    write(
      "fixed.ts",
      `
import { useCallback, useEffect, useRef, useState } from "react";
const useHook = () => {
  const [isOpen, setIsOpen] = useState(false);
  const isOpenRef = useRef(isOpen);
  isOpenRef.current = isOpen;
  const handleToggle = useCallback(() => {
    setIsOpen(!isOpenRef.current);
  }, []);
  useEffect(() => {
    register(handleToggle);
  }, [handleToggle]);
};
`,
    );
    expect(runCheck(testDir)).toHaveLength(0);
  });
});

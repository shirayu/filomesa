import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { runCheck } from "./check-reactnode-inline-wrapper";

describe("check-reactnode-inline-wrapper", () => {
  let testDir: string;
  let srcDir: string;

  const write = (name: string, content: string): void => {
    const filePath = path.join(srcDir, name);
    fs.mkdirSync(path.dirname(filePath), { recursive: true });
    fs.writeFileSync(filePath, content);
  };

  beforeEach(() => {
    testDir = fs.mkdtempSync(path.join(os.tmpdir(), "reactnode-inline-wrapper-"));
    srcDir = path.join(testDir, "frontend", "src");
    fs.mkdirSync(srcDir, { recursive: true });
  });

  afterEach(() => {
    fs.rmSync(testDir, { recursive: true, force: true });
  });

  it("flags a ReactNode named slot rendered directly inside a span", () => {
    write(
      "Bad.tsx",
      `
import type { ReactNode } from "react";

interface DetailItemProps {
  value: ReactNode;
}

export const DetailItem = ({ value }: DetailItemProps) => <span>{value}</span>;
`,
    );

    const issues = runCheck(testDir);
    expect(issues).toHaveLength(1);
    expect(issues[0].file).toBe("frontend/src/Bad.tsx");
    expect(issues[0].message).toContain("ReactNode slot prop");
  });

  it("passes when the slot type is inline-safe", () => {
    write(
      "GoodText.tsx",
      `
interface DetailItemProps {
  value: string;
}

export const DetailItem = ({ value }: DetailItemProps) => <span>{value}</span>;
`,
    );

    expect(runCheck(testDir)).toHaveLength(0);
  });

  it("passes when a ReactNode slot uses a block wrapper", () => {
    write(
      "GoodBlock.tsx",
      `
import type { ReactNode } from "react";

type DetailItemProps = {
  value: ReactNode;
};

export const DetailItem = ({ value }: DetailItemProps) => <div>{value}</div>;
`,
    );

    expect(runCheck(testDir)).toHaveLength(0);
  });

  it("detects aliased destructured slot names", () => {
    write(
      "BadAlias.tsx",
      `
import type { ReactNode } from "react";

type DetailItemProps = {
  description: React.ReactNode;
};

export function DetailItem({ description: body }: DetailItemProps) {
  return <p>{body}</p>;
}
`,
    );

    const issues = runCheck(testDir);
    expect(issues).toHaveLength(1);
    expect(issues[0].file).toBe("frontend/src/BadAlias.tsx");
  });

  it("skips test files and generated frontend types", () => {
    write(
      "Bad.test.tsx",
      `
import type { ReactNode } from "react";
type Props = { value: ReactNode };
export const Bad = ({ value }: Props) => <span>{value}</span>;
`,
    );
    write(
      "types/api/Bad.tsx",
      `
import type { ReactNode } from "react";
type Props = { value: ReactNode };
export const Bad = ({ value }: Props) => <span>{value}</span>;
`,
    );

    expect(runCheck(testDir)).toHaveLength(0);
  });
});

import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { isInvalidPropsCountExemptionReason, runCheck } from "./check-frontend-props-count";

describe("check-frontend-props-count", () => {
  let testDir: string;
  let srcDir: string;

  const write = (name: string, content: string): void => {
    const filePath = path.join(srcDir, name);
    fs.mkdirSync(path.dirname(filePath), { recursive: true });
    fs.writeFileSync(filePath, content);
  };

  beforeEach(() => {
    testDir = fs.mkdtempSync(path.join(os.tmpdir(), "frontend-props-count-"));
    srcDir = path.join(testDir, "frontend", "src");
    fs.mkdirSync(srcDir, { recursive: true });
  });

  afterEach(() => {
    fs.rmSync(testDir, { recursive: true, force: true });
  });

  it("allows seven explicit props", () => {
    write(
      "Good.tsx",
      `
interface GoodProps {
  one: string;
  two: string;
  three: string;
  four: string;
  five: string;
  six: string;
  seven: string;
}
`,
    );

    expect(runCheck(testDir)).toHaveLength(0);
  });

  it("flags eight explicit props", () => {
    write(
      "Bad.tsx",
      `
interface BadProps {
  one: string;
  two: string;
  three: string;
  four: string;
  five: string;
  six: string;
  seven: string;
  eight: string;
}
`,
    );

    const issues = runCheck(testDir);
    expect(issues).toHaveLength(1);
    expect(issues[0].message).toContain("BadProps declares 8 explicit custom props");
  });

  it("ignores inherited HTML attributes but still counts custom props", () => {
    write(
      "Html.tsx",
      `
import type { ComponentProps } from "react";

type GoodButtonProps = ComponentProps<"button"> & {
  one: string;
  two: string;
  three: string;
  four: string;
  five: string;
  six: string;
  seven: string;
};

interface BadButtonProps extends React.ButtonHTMLAttributes<HTMLButtonElement> {
  one: string;
  two: string;
  three: string;
  four: string;
  five: string;
  six: string;
  seven: string;
  eight: string;
}
`,
    );

    const issues = runCheck(testDir);
    expect(issues).toHaveLength(1);
    expect(issues[0].message).toContain("BadButtonProps declares 8 explicit custom props");
  });

  it("ignores VariantProps while counting explicit custom props", () => {
    write(
      "Variant.tsx",
      `
import type { VariantProps } from "class-variance-authority";

type BadProps = VariantProps<typeof variants> & {
  one: string;
  two: string;
  three: string;
  four: string;
  five: string;
  six: string;
  seven: string;
  eight: string;
};
`,
    );

    expect(runCheck(testDir)).toHaveLength(1);
  });

  it("allows a valid exemption reason and rejects missing reasons", () => {
    write(
      "Exemptions.tsx",
      `
// lint: props-count-exempt - This is a stable adapter boundary for a virtualized table.
interface AllowedProps {
  one: string;
  two: string;
  three: string;
  four: string;
  five: string;
  six: string;
  seven: string;
  eight: string;
}

// lint: props-count-exempt -
interface BadExemptionProps {
  one: string;
  two: string;
  three: string;
  four: string;
  five: string;
  six: string;
  seven: string;
  eight: string;
}
`,
    );

    const issues = runCheck(testDir);
    expect(issues).toHaveLength(2);
    expect(issues[0].message).toContain("Invalid props-count exemption");
    expect(issues[1].message).toContain("BadExemptionProps declares 8 explicit custom props");
  });

  it.each(["", "todo", "temporary", "temp", "tbd"])("rejects weak exemption reason %j", (reason) => {
    expect(isInvalidPropsCountExemptionReason(reason)).toBe(true);
  });

  it("accepts a concrete exemption reason", () => {
    expect(isInvalidPropsCountExemptionReason("Stable adapter boundary for a virtualized table.")).toBe(false);
  });

  it("flags product ComponentProps re-publication outside shared UI primitives", () => {
    write(
      "Wrapper.tsx",
      `
import type { ComponentProps } from "react";

declare const ProductComponent: () => JSX.Element;

type WrapperProps = ComponentProps<typeof ProductComponent>;
`,
    );

    const issues = runCheck(testDir);
    expect(issues).toHaveLength(1);
    expect(issues[0].message).toContain("republishes product component props");
  });

  it("flags product ComponentProps re-publication in interface members", () => {
    write(
      "MemberWrapper.tsx",
      `
import type { ComponentProps } from "react";

declare const ProductComponent: (props: { value: string }) => JSX.Element;

interface WrapperProps {
  value: ComponentProps<typeof ProductComponent>["value"];
}
`,
    );

    const issues = runCheck(testDir);
    expect(issues).toHaveLength(1);
    expect(issues[0].message).toContain("republishes product component props");
  });

  it("allows primitive ComponentProps re-publication inside shared UI wrappers", () => {
    write(
      "components/ui/select.tsx",
      `
import type { ComponentPropsWithoutRef } from "react";
import * as SelectPrimitive from "@radix-ui/react-select";

type SelectContentProps = ComponentPropsWithoutRef<typeof SelectPrimitive.Content>;
`,
    );

    expect(runCheck(testDir)).toHaveLength(0);
  });

  it("counts inline and local alias object members in intersections", () => {
    write(
      "Intersection.tsx",
      `
type GroupOne = {
  one: string;
  two: string;
  three: string;
  four: string;
};

type GroupTwo = {
  five: string;
  six: string;
  seven: string;
  eight: string;
};

type BadProps = BaseProps & {
  one: string;
  two: string;
  three: string;
  four: string;
  five: string;
  six: string;
  seven: string;
  eight: string;
};

type AlsoBadProps = GroupOne & GroupTwo;

type GoodProps = Pick<BaseProps, "one" | "two" | "three" | "four" | "five" | "six" | "seven" | "eight">;
`,
    );

    const issues = runCheck(testDir);
    expect(issues).toHaveLength(2);
    expect(issues[0].message).toContain("BadProps declares 8 explicit custom props");
    expect(issues[1].message).toContain("AlsoBadProps declares 8 explicit custom props");
  });
});

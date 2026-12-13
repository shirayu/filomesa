import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { runCheck } from "./check-timer-lifecycle";

describe("check-timer-lifecycle", () => {
  let rootDir: string;
  let srcDir: string;

  beforeEach(() => {
    rootDir = fs.mkdtempSync(path.join(os.tmpdir(), "timer-lifecycle-"));
    srcDir = path.join(rootDir, "frontend", "src");
    fs.mkdirSync(srcDir, { recursive: true });
  });

  afterEach(() => {
    fs.rmSync(rootDir, { recursive: true, force: true });
  });

  const writeSrc = (name: string, content: string) => {
    const filePath = path.join(srcDir, name);
    fs.mkdirSync(path.dirname(filePath), { recursive: true });
    fs.writeFileSync(filePath, content, "utf8");
  };

  it("fails on a timer created in an event handler of a hook file", () => {
    writeSrc(
      "hooks/useThing.ts",
      `
export const useThing = () => {
  const start = () => {
    setTimeout(() => console.log("late"), 100);
  };
  return start;
};
      `,
    );

    const issues = runCheck(rootDir);

    expect(issues).toHaveLength(1);
    expect(issues[0]?.file).toBe("frontend/src/hooks/useThing.ts");
    expect(issues[0]?.message).toContain("useTimeoutScheduler");
  });

  it.each([
    "window.setTimeout(() => {}, 1)",
    "globalThis.setTimeout(() => {}, 1)",
    "setInterval(() => {}, 1)",
    "window.setInterval(() => {}, 1)",
  ])("fails on %s in a component file", (call) => {
    writeSrc("components/Thing.tsx", `export const Thing = () => { const go = () => { ${call}; }; return go; };`);

    expect(runCheck(rootDir)).toHaveLength(1);
  });

  it("allows a timer created inside an effect callback", () => {
    writeSrc(
      "hooks/useTick.ts",
      `
export const useTick = () => {
  useEffect(() => {
    const id = setInterval(() => {}, 1000);
    return () => clearInterval(id);
  }, []);
};
      `,
    );

    expect(runCheck(rootDir)).toEqual([]);
  });

  it("allows a timer inside React.useLayoutEffect", () => {
    writeSrc(
      "components/Thing.tsx",
      `
export const Thing = () => {
  React.useLayoutEffect(() => {
    const id = window.setTimeout(() => {}, 1);
    return () => window.clearTimeout(id);
  }, []);
  return null;
};
      `,
    );

    expect(runCheck(rootDir)).toEqual([]);
  });

  it("fails on a timer inside a handler defined within an effect", () => {
    writeSrc(
      "hooks/useThing.ts",
      `
export const useThing = (el: HTMLElement) => {
  useEffect(() => {
    const onClick = () => setTimeout(() => {}, 1000);
    el.addEventListener("click", onClick);
    return () => el.removeEventListener("click", onClick);
  }, [el]);
};
      `,
    );

    expect(runCheck(rootDir)).toHaveLength(1);
  });

  it("fails on self.setTimeout outside an effect", () => {
    writeSrc("components/Thing.tsx", "export const Thing = () => () => self.setTimeout(() => {}, 1);");

    expect(runCheck(rootDir)).toHaveLength(1);
  });

  it("does not treat a handler defined next to an effect as effect-scoped", () => {
    writeSrc(
      "hooks/useThing.ts",
      `
export const useThing = () => {
  useEffect(() => {}, []);
  return () => setTimeout(() => {}, 1);
};
      `,
    );

    expect(runCheck(rootDir)).toHaveLength(1);
  });

  it("allows a reasoned exemption on the preceding line", () => {
    writeSrc(
      "hooks/useThing.ts",
      `
export const useThing = () => () => {
  // lint: timer-lifecycle-exempt - cleared by the owning service
  setTimeout(() => {}, 1);
};
      `,
    );

    expect(runCheck(rootDir)).toEqual([]);
  });

  it("honors an exemption that follows a template literal with substitutions", () => {
    writeSrc(
      "hooks/useThing.ts",
      `
export const useThing = (name: string) => () => {
  const label = \`hello \${name}\`;
  // lint: timer-lifecycle-exempt - cleared by the owning service
  setTimeout(() => console.log(label), 1);
};
      `,
    );

    expect(runCheck(rootDir)).toEqual([]);
  });

  it("ignores plain modules and test files", () => {
    writeSrc("lib/delay.ts", "export const delay = () => new Promise((r) => setTimeout(r, 1));");
    writeSrc("hooks/useThing.test.ts", "setTimeout(() => {}, 1);");

    expect(runCheck(rootDir)).toEqual([]);
  });
});

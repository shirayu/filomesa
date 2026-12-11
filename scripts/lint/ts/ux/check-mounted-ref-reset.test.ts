import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { runCheck } from "./check-mounted-ref-reset";

describe("check-mounted-ref-reset", () => {
  let rootDir: string;
  let srcDir: string;

  beforeEach(() => {
    rootDir = fs.mkdtempSync(path.join(os.tmpdir(), "mounted-ref-reset-"));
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

  it("fails when a mounted ref is only ever set to false in cleanup", () => {
    writeSrc(
      "hooks/useThing.ts",
      `
export const useThing = () => {
  const isMountedRef = useRef(true);

  useEffect(() => {
    return () => {
      isMountedRef.current = false;
    };
  }, []);
};
      `,
    );

    const issues = runCheck(rootDir);

    expect(issues).toHaveLength(1);
    expect(issues[0]?.message).toContain("isMountedRef");
    expect(issues[0]?.message).toContain("StrictMode");
  });

  it("allows resetting the ref to true at the top of the same mount effect", () => {
    writeSrc(
      "hooks/useThing.ts",
      `
export const useThing = () => {
  const isMountedRef = useRef(true);

  useEffect(() => {
    isMountedRef.current = true;
    return () => {
      isMountedRef.current = false;
    };
  }, []);
};
      `,
    );

    expect(runCheck(rootDir)).toHaveLength(0);
  });

  it("allows resetting the ref synchronously during render", () => {
    writeSrc(
      "hooks/useThing.ts",
      `
export const useThing = () => {
  const isMountedRef = useRef(true);
  isMountedRef.current = true;

  useEffect(() => {
    return () => {
      isMountedRef.current = false;
    };
  }, []);
};
      `,
    );

    expect(runCheck(rootDir)).toHaveLength(0);
  });

  it("allows a ref recycled as a pending flag from a nested callback, not mount tracking", () => {
    writeSrc(
      "hooks/usePendingJump.ts",
      `
export const usePendingJump = () => {
  const pendingJumpRef = useRef(false);

  const scrollToTarget = useCallback(() => {
    pendingJumpRef.current = true;
  }, []);

  useEffect(() => {
    return () => {
      pendingJumpRef.current = false;
    };
  }, []);

  return { scrollToTarget };
};
      `,
    );

    expect(runCheck(rootDir)).toHaveLength(0);
  });

  it("allows a reasoned exemption", () => {
    writeSrc(
      "hooks/useThing.ts",
      `
export const useThing = () => {
  const isMountedRef = useRef(true);

  // lint: mounted-ref-reset-exempt - remount is impossible for this singleton provider
  useEffect(() => {
    return () => {
      isMountedRef.current = false;
    };
  }, []);
};
      `,
    );

    expect(runCheck(rootDir)).toHaveLength(0);
  });
});

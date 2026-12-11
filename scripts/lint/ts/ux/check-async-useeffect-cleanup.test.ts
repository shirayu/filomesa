import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { runCheck } from "./check-async-useeffect-cleanup";

describe("check-async-useeffect-cleanup", () => {
  let testDir: string;
  let srcDir: string;

  beforeEach(() => {
    testDir = fs.mkdtempSync(path.join(os.tmpdir(), "test-async-useeffect-"));
    srcDir = path.join(testDir, "frontend", "src");
    fs.mkdirSync(srcDir, { recursive: true });
  });

  afterEach(() => {
    fs.rmSync(testDir, { recursive: true, force: true });
  });

  const write = (name: string, code: string) => {
    fs.writeFileSync(path.join(srcDir, name), code);
  };

  it("detects async inner function calling setState without cleanup", () => {
    write(
      "bad.tsx",
      `
import { useEffect, useState } from "react";
export function Component({ lang }: { lang: string }) {
  const [html, setHtml] = useState("");
  useEffect(() => {
    const highlight = async () => {
      const result = await doHighlight(lang);
      setHtml(result);
    };
    highlight();
  }, [lang]);
}
`,
    );

    const issues = runCheck(testDir);
    expect(issues).toHaveLength(1);
    expect(issues[0].message).toContain("useEffect with non-empty deps");
    expect(issues[0].file).toContain("bad.tsx");
  });

  it("does not flag when cleanup returns a cancel flag", () => {
    write(
      "good-cancel.tsx",
      `
import { useEffect, useState } from "react";
export function Component({ lang }: { lang: string }) {
  const [html, setHtml] = useState("");
  useEffect(() => {
    let cancelled = false;
    const highlight = async () => {
      const result = await doHighlight(lang);
      if (!cancelled) setHtml(result);
    };
    highlight();
    return () => { cancelled = true; };
  }, [lang]);
}
`,
    );

    const issues = runCheck(testDir);
    expect(issues).toHaveLength(0);
  });

  it("does not flag when deps array is empty", () => {
    write(
      "good-empty-deps.tsx",
      `
import { useEffect, useState } from "react";
export function Component() {
  const [data, setData] = useState(null);
  useEffect(() => {
    const load = async () => {
      const result = await fetchData();
      setData(result);
    };
    load();
  }, []);
}
`,
    );

    const issues = runCheck(testDir);
    expect(issues).toHaveLength(0);
  });

  it("does not flag when there is no deps array", () => {
    write(
      "good-no-deps.tsx",
      `
import { useEffect, useState } from "react";
export function Component({ value }: { value: string }) {
  const [result, setResult] = useState("");
  useEffect(() => {
    const compute = async () => {
      const r = await process(value);
      setResult(r);
    };
    compute();
  });
}
`,
    );

    const issues = runCheck(testDir);
    expect(issues).toHaveLength(0);
  });

  it("does not flag when the async function does not call setState", () => {
    write(
      "good-no-setstate.tsx",
      `
import { useEffect } from "react";
export function Component({ id }: { id: string }) {
  useEffect(() => {
    const log = async () => {
      await sendAnalytics(id);
    };
    log();
  }, [id]);
}
`,
    );

    const issues = runCheck(testDir);
    expect(issues).toHaveLength(0);
  });

  it("does not flag when cleanup returns an identifier", () => {
    write(
      "good-cleanup-ident.tsx",
      `
import { useEffect, useState } from "react";
export function Component({ query }: { query: string }) {
  const [results, setResults] = useState([]);
  useEffect(() => {
    let cancelled = false;
    const search = async () => {
      const data = await doSearch(query);
      if (!cancelled) setResults(data);
    };
    search();
    const cleanup = () => { cancelled = true; };
    return cleanup;
  }, [query]);
}
`,
    );

    const issues = runCheck(testDir);
    expect(issues).toHaveLength(0);
  });

  it("detects violation in .ts file (not just .tsx)", () => {
    write(
      "bad.ts",
      `
import { useEffect, useState } from "react";
export function useMyHook(dep: string) {
  const [value, setValue] = useState("");
  useEffect(() => {
    const load = async () => {
      const r = await fetch(dep);
      setValue(await r.text());
    };
    load();
  }, [dep]);
}
`,
    );

    const issues = runCheck(testDir);
    expect(issues).toHaveLength(1);
    expect(issues[0].file).toContain("bad.ts");
  });

  it("respects lint-ignore comment", () => {
    write(
      "ignored.tsx",
      `
import { useEffect, useState } from "react";
export function Component({ lang }: { lang: string }) {
  const [html, setHtml] = useState("");
  // lint-ignore: async-useeffect-cleanup
  useEffect(() => {
    const highlight = async () => {
      const result = await doHighlight(lang);
      setHtml(result);
    };
    highlight();
  }, [lang]);
}
`,
    );

    const issues = runCheck(testDir);
    expect(issues).toHaveLength(0);
  });

  it("does not flag async function declaration instead of expression with deps=[]", () => {
    write(
      "good-fn-decl-empty-deps.tsx",
      `
import { useEffect, useState } from "react";
export function Component() {
  const [data, setData] = useState(null);
  useEffect(() => {
    async function load() {
      const result = await fetchData();
      setData(result);
    }
    load();
  }, []);
}
`,
    );

    const issues = runCheck(testDir);
    expect(issues).toHaveLength(0);
  });

  it("detects async function declaration (not expression) with non-empty deps", () => {
    write(
      "bad-fn-decl.tsx",
      `
import { useEffect, useState } from "react";
export function Component({ id }: { id: string }) {
  const [data, setData] = useState(null);
  useEffect(() => {
    async function load() {
      const result = await fetchById(id);
      setData(result);
    }
    load();
  }, [id]);
}
`,
    );

    const issues = runCheck(testDir);
    expect(issues).toHaveLength(1);
  });

  it("does not flag React.useEffect when deps are empty", () => {
    write(
      "good-react-useeffect.tsx",
      `
import React, { useState } from "react";
export function Component() {
  const [x, setX] = useState(0);
  React.useEffect(() => {
    const load = async () => {
      const v = await getValue();
      setX(v);
    };
    load();
  }, []);
}
`,
    );

    const issues = runCheck(testDir);
    expect(issues).toHaveLength(0);
  });

  it("detects React.useEffect with non-empty deps", () => {
    write(
      "bad-react-useeffect.tsx",
      `
import React, { useState } from "react";
export function Component({ id }: { id: string }) {
  const [x, setX] = useState(0);
  React.useEffect(() => {
    const load = async () => {
      const v = await getById(id);
      setX(v);
    };
    load();
  }, [id]);
}
`,
    );

    const issues = runCheck(testDir);
    expect(issues).toHaveLength(1);
  });
});

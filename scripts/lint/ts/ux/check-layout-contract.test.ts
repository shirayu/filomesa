import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { afterEach, describe, expect, it } from "vitest";
import { runCheck } from "./check-layout-contract";

const tempDirs: string[] = [];

const createProject = (content: string, tableSource = '"relative w-full min-w-0"; "overflow-x-auto";') => {
  const rootDir = fs.mkdtempSync(path.join(os.tmpdir(), "layout-contract-"));
  const filePath = path.join(rootDir, "frontend", "src", "feature.tsx");
  fs.mkdirSync(path.dirname(filePath), { recursive: true });
  fs.writeFileSync(filePath, content, "utf8");
  const tablePath = path.join(rootDir, "frontend", "src", "components", "ui", "table.tsx");
  fs.mkdirSync(path.dirname(tablePath), { recursive: true });
  fs.writeFileSync(tablePath, tableSource, "utf8");
  tempDirs.push(rootDir);
  return rootDir;
};

afterEach(() => {
  for (const dir of tempDirs) fs.rmSync(dir, { recursive: true, force: true });
  tempDirs.length = 0;
});

describe("check-layout-contract", () => {
  it("requires a named responsive mode for production tables", () => {
    const rootDir = createProject(`
      import { Table } from "@/components/ui/table";
      export const Feature = () => <Table>Rows</Table>;
    `);

    expect(runCheck(rootDir)[0]?.message).toContain("explicit responsiveMode");
  });

  it.each(["fit", "adaptive", "scroll"])('accepts the "%s" table mode', (mode) => {
    const rootDir = createProject(`
      import { Table } from "@/components/ui/table";
      export const Feature = () => <Table responsiveMode="${mode}">Rows</Table>;
    `);

    expect(runCheck(rootDir)).toHaveLength(0);
  });

  it("rejects bounded vertical overflow in the shared Table container while allowing sticky horizontal scrolling", () => {
    const positiveRoot = createProject(`
      import { Table } from "@/components/ui/table";
      export const Feature = () => <Table responsiveMode="scroll" stickyHeader>Rows</Table>;
    `);
    expect(runCheck(positiveRoot)).toHaveLength(0);

    const parentSurfaceRoot = createProject(`
      import { Table } from "@/components/ui/table";
      export const Feature = () => (
        <section className="max-h-[400px] overflow-y-auto">
          <Table responsiveMode="scroll" stickyHeader>Rows</Table>
        </section>
      );
    `);
    expect(runCheck(parentSurfaceRoot)).toHaveLength(0);

    const negativeRoot = createProject(
      `import { Table } from "@/components/ui/table"; export const Feature = () => <Table responsiveMode="scroll">Rows</Table>;`,
      '"max-h-[400px] overflow-y-auto";',
    );
    expect(runCheck(negativeRoot).some((issue) => issue.message.includes("must not own vertical scrolling"))).toBe(
      true,
    );
  });

  it("rejects invalid and legacy table mode props", () => {
    const rootDir = createProject(`
      import { Table } from "@/components/ui/table";
      export const Feature = () => <Table responsiveMode="wide" fitToWidth>Rows</Table>;
    `);

    expect(runCheck(rootDir)).toHaveLength(1);
    expect(runCheck(rootDir)[0]?.message).toContain("fitToWidth");
  });

  it("rejects structural modal class overrides while allowing content styling", () => {
    const rootDir = createProject(`
      import { FormModalTemplate } from "@/components/layout/modal-templates";
      export const Feature = () => <FormModalTemplate open onOpenChange={() => undefined} category="chat" title="Form" className="max-w-5xl" />;
    `);

    expect(runCheck(rootDir)[0]?.message).toContain("max-w-5xl");
  });

  it("requires complete metadata for modal layout exemptions", () => {
    const rootDir = createProject(`
      import { FormModalTemplate } from "@/components/layout/modal-templates";
      export const Feature = () => (
        <>
          {/* lint: modal-layout-exempt - custom workspace */}
          <FormModalTemplate open onOpenChange={() => undefined} category="chat" title="Form" className="max-w-5xl" />
        </>
      );
    `);

    expect(runCheck(rootDir)[0]?.message).toContain("reason, owner, and follow-up");
  });

  it("accepts a complete modal layout exemption and named width", () => {
    const rootDir = createProject(`
      import { FormModalTemplate } from "@/components/layout/modal-templates";
      export const Feature = () => (
        <>
          {/* lint: modal-layout-exempt - custom workspace; owner=feature; follow-up=none */}
          <FormModalTemplate open onOpenChange={() => undefined} category="chat" title="Form" width="xl" className="max-w-5xl" />
        </>
      );
    `);

    expect(runCheck(rootDir)).toHaveLength(0);
  });

  it("rejects an unknown modal width family", () => {
    const rootDir = createProject(`
      import { DetailModalTemplate } from "@/components/layout/modal-templates";
      export const Feature = () => <DetailModalTemplate open onOpenChange={() => undefined} category="chat" title="Details" width="wide" />;
    `);

    expect(runCheck(rootDir)[0]?.message).toContain("named");
  });
});

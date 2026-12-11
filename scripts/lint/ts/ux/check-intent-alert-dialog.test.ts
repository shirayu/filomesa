import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { runCheck } from "./check-intent-alert-dialog";

describe("check-intent-alert-dialog", () => {
  let rootDir: string;
  let sourceDir: string;

  beforeEach(() => {
    rootDir = fs.mkdtempSync(path.join(os.tmpdir(), "intent-alert-dialog-"));
    sourceDir = path.join(rootDir, "frontend", "src");
    fs.mkdirSync(sourceDir, { recursive: true });
  });

  afterEach(() => fs.rmSync(rootDir, { recursive: true, force: true }));

  const write = (relativePath: string, content: string) => {
    const filePath = path.join(sourceDir, relativePath);
    fs.mkdirSync(path.dirname(filePath), { recursive: true });
    fs.writeFileSync(filePath, content);
  };

  it.each([
    `import { AlertDialogContent } from "@/components/ui/alert-dialog";`,
    `import { AlertDialogContent as Content } from "@/components/ui/alert-dialog";`,
    `import * as Dialog from "@/components/ui/alert-dialog";`,
  ])("detects a direct alert primitive import", (source) => {
    write("feature.tsx", source);
    expect(runCheck(rootDir)).toHaveLength(1);
  });

  it("allows IntentAlertDialog", () => {
    write("feature.tsx", `import { IntentAlertDialog } from "@/components/ui/intent-alert-dialog";`);
    expect(runCheck(rootDir)).toHaveLength(0);
  });

  it("requires a purpose for DialogContent", () => {
    write(
      "feature.tsx",
      `import { DialogContent } from "@/components/ui/dialog";
export const Feature = () => <DialogContent>Details</DialogContent>;`,
    );
    expect(runCheck(rootDir)[0]?.message).toContain("requires");
  });

  it.each(["form", "editor", "detail", "multi-step", "picker"])(
    "requires a modal template or exemption for the %s purpose",
    (purpose) => {
      write(
        "feature.tsx",
        `import { DialogContent } from "@/components/ui/dialog";
export const Feature = () => (
  <>
    {/* lint: dialog-purpose - ${purpose} */}
    <DialogContent><div>Content</div></DialogContent>
  </>
);`,
      );
      expect(runCheck(rootDir)[0]?.message).toContain("modal template");
    },
  );

  it.each(["form", "editor", "detail", "multi-step", "picker"])(
    "allows a reasoned modal template exemption",
    (purpose) => {
      write(
        "feature.tsx",
        `import { DialogContent } from "@/components/ui/dialog";
export const Feature = () => (
  <>
    {/* lint: dialog-purpose - ${purpose}; lint: modal-template-exempt - custom workspace */}
    <DialogContent><div>Content</div></DialogContent>
  </>
);`,
      );
      expect(runCheck(rootDir)).toHaveLength(0);
    },
  );

  it.each(["confirmation", "unknown"])("rejects the %s purpose", (purpose) => {
    write(
      "feature.tsx",
      `import { DialogContent } from "@/components/ui/dialog";
export const Feature = () => (
  <>
    {/* lint: dialog-purpose - ${purpose} */}
    <DialogContent>Content</DialogContent>
  </>
);`,
    );
    expect(runCheck(rootDir)).toHaveLength(1);
  });

  it.each([
    `import { DialogContent as Content } from "@/components/ui/dialog";
export const Feature = () => <Content>Content</Content>;`,
    `import * as Dialog from "@/components/ui/dialog";
export const Feature = () => <Dialog.DialogContent>Content</Dialog.DialogContent>;`,
  ])("checks aliased and namespace DialogContent", (source) => {
    write("feature.tsx", source);
    expect(runCheck(rootDir)).toHaveLength(1);
  });

  it("checks every DialogContent in a file", () => {
    write(
      "feature.tsx",
      `import { DialogContent } from "@/components/ui/dialog";
export const Feature = () => <>
  {/* lint: dialog-purpose - detail */}
  <DialogContent>Classified</DialogContent>
  <DialogContent>Missing</DialogContent>
</>;`,
    );
    expect(runCheck(rootDir)).toHaveLength(2);
  });

  it.each([
    `<DialogFooter><Button variant="destructive">Delete</Button></DialogFooter>`,
    "<DialogFooter><Button>Cancel</Button><Button>Continue</Button></DialogFooter>",
  ])("detects confirmation-like dialog structure", (content) => {
    write(
      "feature.tsx",
      `import { DialogContent, DialogFooter } from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";
export const Feature = () => <>
  {/* lint: dialog-purpose - detail */}
  <DialogContent>${content}</DialogContent>
</>;`,
    );
    expect(runCheck(rootDir)[0]?.message).toContain("simple confirmation");
  });

  it("flags a form with cancel and submit actions when it bypasses modal templates", () => {
    write(
      "feature.tsx",
      `import { DialogContent, DialogFooter } from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";
export const Feature = () => <>
  {/* lint: dialog-purpose - form */}
  <DialogContent><form><input /><DialogFooter><Button>Cancel</Button><Button>Save</Button></DialogFooter></form></DialogContent>
</>;`,
    );
    expect(runCheck(rootDir)[0]?.message).toContain("modal template");
  });

  it("allows a reasoned JSX exemption", () => {
    write(
      "feature.tsx",
      `import { DialogContent } from "@/components/ui/dialog";
export const Feature = () => <>
  {/* lint: intent-alert-dialog-exempt - embedded transaction confirmation */}
  <DialogContent>Special</DialogContent>
</>;`,
    );
    expect(runCheck(rootDir)).toHaveLength(0);
  });

  it("rejects an exemption without a reason", () => {
    write(
      "feature.tsx",
      `import { DialogContent } from "@/components/ui/dialog";
export const Feature = () => <>
  {/* lint: intent-alert-dialog-exempt - */}
  <DialogContent>Special</DialogContent>
</>;`,
    );
    expect(runCheck(rootDir)).toHaveLength(1);
  });

  it("allows primitive implementations and test fixtures", () => {
    write("components/ui/dialog.tsx", "export const DialogContent = null;");
    write("components/ui/alert-dialog.tsx", "export const AlertDialogContent = null;");
    write("components/layout/modal-templates.tsx", 'import { DialogContent } from "@/components/ui/dialog";');
    write("fixture.test.tsx", `import { DialogContent } from "@/components/ui/dialog";`);
    expect(runCheck(rootDir)).toHaveLength(0);
  });
});

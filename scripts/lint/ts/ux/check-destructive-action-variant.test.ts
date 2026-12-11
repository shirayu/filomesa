import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { isInvalidDestructiveActionExemptionReason, runCheck } from "./check-destructive-action-variant";

describe("check-destructive-action-variant", () => {
  let testDir: string;
  let srcDir: string;

  const write = (name: string, content: string): void => {
    const filePath = path.join(srcDir, name);
    fs.mkdirSync(path.dirname(filePath), { recursive: true });
    fs.writeFileSync(filePath, content);
  };

  beforeEach(() => {
    testDir = fs.mkdtempSync(path.join(os.tmpdir(), "destructive-action-variant-"));
    srcDir = path.join(testDir, "frontend", "src");
    fs.mkdirSync(srcDir, { recursive: true });
  });

  afterEach(() => {
    fs.rmSync(testDir, { recursive: true, force: true });
  });

  it("allows destructive variants for delete buttons", () => {
    write(
      "Good.tsx",
      `
import { Trash2 } from "lucide-react";
export const Good = ({ onDelete }: { onDelete: () => void }) => (
  <Button variant="destructive" onClick={onDelete}><Trash2 /></Button>
);
`,
    );

    expect(runCheck(testDir)).toHaveLength(0);
  });

  it("flags a non-destructive variant on a delete button", () => {
    write(
      "Bad.tsx",
      `
import { Trash2 } from "lucide-react";
export const Bad = ({ onDelete }: { onDelete: () => void }) => (
  <Button variant="ghost" onClick={() => onDelete()}><Trash2 /></Button>
);
`,
    );

    const issues = runCheck(testDir);
    expect(issues).toHaveLength(1);
    expect(issues[0].message).toContain('variant="destructive"');
  });

  it("detects a remove callback without a delete icon", () => {
    write(
      "Remove.tsx",
      `export const Remove = ({ remove }: { remove: () => void }) => <Button variant="outline" onClick={remove}>Remove</Button>;`,
    );

    expect(runCheck(testDir)).toHaveLength(1);
  });

  it("ignores confirmation dialog triggers", () => {
    write(
      "Trigger.tsx",
      `
import { Trash2 } from "lucide-react";
export const Trigger = ({ setDialogOpen }: { setDialogOpen: (open: boolean) => void }) => (
  <Button variant="outline" onClick={() => setDialogOpen(true)}><Trash2 /></Button>
);
`,
    );

    expect(runCheck(testDir)).toHaveLength(0);
  });

  it("allows a stable exemption and rejects a weak exemption", () => {
    write(
      "Exempt.tsx",
      `
import { Trash2 } from "lucide-react";
export const Exempt = ({ onDelete }: { onDelete: () => void }) => (
  // lint: destructive-action-variant-exempt - legacy workflow owns the affordance
  <Button variant="ghost" onClick={onDelete}><Trash2 /></Button>
);
`,
    );
    write(
      "Weak.tsx",
      `
import { Trash2 } from "lucide-react";
export const Weak = ({ onDelete }: { onDelete: () => void }) => (
  // lint: destructive-action-variant-exempt - todo
  <Button variant="ghost" onClick={onDelete}><Trash2 /></Button>
);
`,
    );

    const issues = runCheck(testDir);
    expect(issues).toHaveLength(1);
    expect(issues[0].message).toContain("Invalid destructive action variant exemption");
  });

  it("allows a stable exemption written as a JSX sibling comment and rejects a weak one", () => {
    write(
      "JsxExempt.tsx",
      `
import { Trash2 } from "lucide-react";
export const JsxExempt = ({ onDelete }: { onDelete: () => void }) => (
  <div>
    {/* lint: destructive-action-variant-exempt - opens a confirmation dialog that carries the destructive affordance */}
    <Button variant="ghost" onClick={onDelete}><Trash2 /></Button>
  </div>
);
`,
    );
    write(
      "JsxWeak.tsx",
      `
import { Trash2 } from "lucide-react";
export const JsxWeak = ({ onDelete }: { onDelete: () => void }) => (
  <div>
    {/* lint: destructive-action-variant-exempt - todo */}
    <Button variant="ghost" onClick={onDelete}><Trash2 /></Button>
  </div>
);
`,
    );

    const issues = runCheck(testDir);
    expect(issues).toHaveLength(1);
    expect(issues[0].file).toBe("frontend/src/JsxWeak.tsx");
    expect(issues[0].message).toContain("Invalid destructive action variant exemption");
  });

  it("requires explicit variants for IntentAlertDialog actions", () => {
    write(
      "MissingIntentVariant.tsx",
      `import { IntentAlertDialog } from "@/components/ui/intent-alert-dialog";
export const MissingIntentVariant = () => (
  <IntentAlertDialog
    content={{ intent: "info", icon: null, title: "Continue", description: "Description", cancelLabel: "Cancel" }}
    actions={{ primary: { label: "Continue", onClick: () => undefined } }}
  />
);`,
    );

    expect(runCheck(testDir)).toEqual([
      expect.objectContaining({
        file: "frontend/src/MissingIntentVariant.tsx",
        message: expect.stringContaining("closed vocabulary"),
      }),
    ]);
  });

  it("requires destructive variants for destructive intent and destructive labels", () => {
    write(
      "IntentMismatch.tsx",
      `import { IntentAlertDialog } from "@/components/ui/intent-alert-dialog";
export const IntentMismatch = () => (
  <IntentAlertDialog
    content={{ intent: "destructive", icon: null, title: "Delete", description: "Description", cancelLabel: "Cancel" }}
    actions={{ primary: { label: "Delete", variant: "default", onClick: () => undefined } }}
  />
);`,
    );
    write(
      "DiscardMismatch.tsx",
      `import { IntentAlertDialog } from "@/components/ui/intent-alert-dialog";
export const DiscardMismatch = () => (
  <IntentAlertDialog
    content={{ intent: "warning", icon: null, title: "Discard", description: "Description", cancelLabel: "Cancel" }}
    actions={{ primary: { label: "Discard", variant: "outline", onClick: () => undefined } }}
  />
);`,
    );

    const issues = runCheck(testDir);
    expect(issues).toHaveLength(3);
    expect(issues.filter((issue) => issue.file.endsWith("IntentMismatch.tsx"))).toHaveLength(2);
    expect(issues.filter((issue) => issue.file.endsWith("DiscardMismatch.tsx"))).toHaveLength(1);
  });

  it("allows conditional delete and merge actions and non-destructive reset", () => {
    write(
      "AllowedIntentActions.tsx",
      `import { IntentAlertDialog } from "@/components/ui/intent-alert-dialog";
export const AllowedIntentActions = ({ deleting, reset }: { deleting: boolean; reset: () => void }) => (
  <>
    <IntentAlertDialog
      content={{ intent: deleting ? "destructive" : "warning", icon: null, title: "Action", description: "Description", cancelLabel: "Cancel" }}
      actions={{
        primary: {
          label: deleting ? "Delete" : "Merge",
          variant: deleting ? "destructive" : "default",
          onClick: () => undefined,
        },
      }}
    />
    <IntentAlertDialog
      content={{ intent: "info", icon: null, title: "Reset", description: "Description", cancelLabel: "Cancel" }}
      actions={{ primary: { label: "Reset to recommended", variant: "outline", onClick: reset } }}
    />
  </>
);`,
    );

    expect(runCheck(testDir)).toHaveLength(0);
  });

  it("ignores test files", () => {
    write(
      "Sample.test.tsx",
      `import { Trash2 } from "lucide-react"; export const Bad = () => <Button variant="ghost"><Trash2 /></Button>;`,
    );

    expect(runCheck(testDir)).toHaveLength(0);
  });

  describe("isInvalidDestructiveActionExemptionReason", () => {
    it("rejects empty and weak reasons", () => {
      expect(isInvalidDestructiveActionExemptionReason("")).toBe(true);
      expect(isInvalidDestructiveActionExemptionReason("todo")).toBe(true);
    });

    it("accepts a stable reason", () => {
      expect(isInvalidDestructiveActionExemptionReason("legacy workflow owns the affordance")).toBe(false);
    });
  });
});

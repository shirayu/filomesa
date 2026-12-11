import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { isInvalidComposerTriggerSizeExemptionReason, runCheck } from "./check-frontend-composer-trigger-size";

describe("check-frontend-composer-trigger-size", () => {
  let testDir: string;
  let composerDir: string;

  const write = (name: string, content: string): void => {
    const filePath = path.join(composerDir, name);
    fs.mkdirSync(path.dirname(filePath), { recursive: true });
    fs.writeFileSync(filePath, content);
  };

  beforeEach(() => {
    testDir = fs.mkdtempSync(path.join(os.tmpdir(), "frontend-composer-trigger-size-"));
    composerDir = path.join(testDir, "frontend", "src", "features", "chat", "components");
    fs.mkdirSync(composerDir, { recursive: true });
  });

  afterEach(() => {
    fs.rmSync(testDir, { recursive: true, force: true });
  });

  it("allows a top-level trigger Button using icon-lg with no className override", () => {
    write(
      "ChatActions.tsx",
      `
export const ChatActions = () => (
  <Button variant="default" size="icon-lg" aria-label="send">
    <Send className="h-5 w-5" />
  </Button>
);
`,
    );

    expect(runCheck(testDir)).toHaveLength(0);
  });

  it("allows a SelectTrigger with no className size override", () => {
    write(
      "ReasoningEffortSelector.tsx",
      `
export const ReasoningEffortSelector = () => (
  <SelectTrigger className="group w-fit justify-start border-0 bg-transparent px-0 pl-1 shadow-none">
    <SelectValue />
  </SelectTrigger>
);
`,
    );

    expect(runCheck(testDir)).toHaveLength(0);
  });

  it("flags a SelectTrigger className overriding its size with h-N", () => {
    write(
      "SomeOtherComposerSelect.tsx",
      `
export const SomeOtherComposerSelect = () => (
  <SelectTrigger className="group h-8 w-fit justify-start border-0 bg-transparent px-0 pl-1 shadow-none">
    <SelectValue />
  </SelectTrigger>
);
`,
    );

    const issues = runCheck(testDir);
    expect(issues).toHaveLength(1);
    expect(issues[0].message).toContain("SelectTrigger");
  });

  it("exempts the reasoning-effort meter's SelectTrigger from the className size check", () => {
    write(
      "ReasoningEffortSelector.tsx",
      `
export const ReasoningEffortSelector = () => (
  <SelectTrigger className="group h-8 w-fit justify-start border-0 bg-transparent px-0 pl-1 shadow-none">
    <SelectValue />
  </SelectTrigger>
);
`,
    );

    expect(runCheck(testDir)).toHaveLength(0);
  });

  it("flags a Button className overriding its size with size-N", () => {
    write(
      "ComposerAttachMenu.tsx",
      `
export const ComposerAttachMenu = () => (
  <Button variant="ghost" size="icon-lg" className="size-11">
    <Paperclip />
  </Button>
);
`,
    );

    const issues = runCheck(testDir);
    expect(issues).toHaveLength(1);
    expect(issues[0].message).toContain("size-11");
  });

  it("allows a responsive md: shrink pairing", () => {
    write(
      "ComposerAttachMenu.tsx",
      `
export const ComposerAttachMenu = () => (
  <Button variant="ghost" size="icon-lg" className="touch-target h-7 w-7 md:h-6 md:w-6">
    <Paperclip />
  </Button>
);
`,
    );

    expect(runCheck(testDir)).toHaveLength(0);
  });

  it("allows a leading-comment exemption with a stable reason", () => {
    write(
      "ComposerAttachMenu.tsx",
      `
export const ComposerAttachMenu = () => (
  // lint: composer-trigger-size-exempt - round overlay badge sized to the thumbnail corner
  <Button variant="ghost" size="icon-lg" className="absolute h-5 w-5 rounded-full">
    <Paperclip />
  </Button>
);
`,
    );

    expect(runCheck(testDir)).toHaveLength(0);
  });

  it("flags an exemption comment with a weak reason", () => {
    write(
      "ComposerAttachMenu.tsx",
      `
export const ComposerAttachMenu = () => (
  // lint: composer-trigger-size-exempt - todo
  <Button variant="ghost" size="icon-lg" className="h-6 w-6">
    <Paperclip />
  </Button>
);
`,
    );

    const issues = runCheck(testDir);
    expect(issues).toHaveLength(1);
    expect(issues[0].message).toContain("Invalid composer-trigger-size exemption");
  });

  it("skips test files", () => {
    write(
      "ComposerAttachMenu.test.tsx",
      `
export const ComposerAttachMenu = () => (
  <Button variant="ghost" size="icon-lg" className="h-7 w-7">
    <Paperclip />
  </Button>
);
`,
    );

    expect(runCheck(testDir)).toHaveLength(0);
  });

  it("allows all four top-level trigger inventory files using icon-lg", () => {
    write(
      "ComposerAttachMenu.tsx",
      `export const ComposerAttachMenu = () => <Button size="icon-lg"><Paperclip /></Button>;`,
    );
    write("RoleSelector.tsx", `export const RoleSelector = () => <Button size="icon-lg"><User /></Button>;`);
    write(
      "GenerationParameterPopover.tsx",
      `export const GenerationParameterPopover = () => <Button size="icon-lg"><Sliders /></Button>;`,
    );
    write(
      "ChatActions.tsx",
      `export const ChatActions = () => (
        <>
          <Button size="icon-lg"><Send /></Button>
          <Button size="icon-lg"><Square /></Button>
        </>
      );`,
    );

    expect(runCheck(testDir)).toHaveLength(0);
  });

  it("flags a top-level trigger Button whose size prop disagrees with the icon-lg inventory", () => {
    write(
      "GenerationParameterPopover.tsx",
      `
export const GenerationParameterPopover = () => (
  <Button variant="ghost" size="icon-sm" aria-label="generation parameters">
    <Sliders />
  </Button>
);
`,
    );

    const issues = runCheck(testDir);
    expect(issues).toHaveLength(1);
    expect(issues[0].message).toContain('size="icon-sm"');
    expect(issues[0].message).toContain("GenerationParameterPopover.tsx");
  });

  it("allows a non-top-level-inventory file to use a different Button size", () => {
    write(
      "AttachmentReorderHandle.tsx",
      `
export const AttachmentReorderHandle = () => (
  <Button variant="ghost" size="icon-sm" aria-label="reorder">
    <GripVertical />
  </Button>
);
`,
    );

    expect(runCheck(testDir)).toHaveLength(0);
  });

  it("allows a top-level trigger exemption comment for the size prop mismatch with a stable reason", () => {
    write(
      "GenerationParameterPopover.tsx",
      `
export const GenerationParameterPopover = () => (
  // lint: composer-trigger-size-exempt - deliberately smaller secondary popover trigger, tracked separately
  <Button variant="ghost" size="icon-sm" aria-label="generation parameters">
    <Sliders />
  </Button>
);
`,
    );

    expect(runCheck(testDir)).toHaveLength(0);
  });
});

describe("isInvalidComposerTriggerSizeExemptionReason", () => {
  it("rejects empty and placeholder reasons", () => {
    expect(isInvalidComposerTriggerSizeExemptionReason("")).toBe(true);
    expect(isInvalidComposerTriggerSizeExemptionReason("todo")).toBe(true);
    expect(isInvalidComposerTriggerSizeExemptionReason("TBD")).toBe(true);
  });

  it("accepts a concrete reason", () => {
    expect(isInvalidComposerTriggerSizeExemptionReason("deliberately smaller secondary popover trigger")).toBe(false);
  });
});

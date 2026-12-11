import { describe, expect, it } from "vitest";
import { MODAL_LAYOUT, PAGE_LAYOUT, SECTION_HEADING, SURFACE_LAYOUT, TABLE_LAYOUT } from "./layout-tokens";

describe("page width tokens", () => {
  it("exposes exactly the content and detail width keys", () => {
    expect(Object.keys(PAGE_LAYOUT.widths).sort()).toEqual(["content", "detail", "readable"]);
  });

  it("keeps the standard page content width wide across dashboard, list, and settings pages", () => {
    expect(PAGE_LAYOUT.widths.content).toBe("max-w-7xl");
  });

  it("uses one vertical rhythm for page bodies and grouped sections", () => {
    expect(PAGE_LAYOUT.body).toBe(PAGE_LAYOUT.section);
    expect(PAGE_LAYOUT.body).toContain("space-y-6");
  });

  it("keeps the detail width narrower for single-column reading pages", () => {
    expect(PAGE_LAYOUT.widths.detail).toBe("max-w-4xl");
  });

  it("exposes a narrower readable measure for prose-heavy surfaces", () => {
    expect(PAGE_LAYOUT.widths.readable).toBe("max-w-3xl");
  });

  it("keeps page sections flat while indenting the h3 group under its h2 band", () => {
    expect(SURFACE_LAYOUT.pageSection.root).toContain("space-y-5");
    expect(SURFACE_LAYOUT.pageSection.rootCompact).toContain("space-y-3");
    expect(SURFACE_LAYOUT.pageSection.rootCompact).toContain("pl-4");
    expect(SURFACE_LAYOUT.pageSection.body).not.toContain("border");
  });

  it("gives each section heading level one closed, single-sourced style", () => {
    expect(SECTION_HEADING.h2.container).toContain("bg-muted/40");
    expect(SECTION_HEADING.h2.container).toContain("rounded-md");
    expect(SECTION_HEADING.h2.text).toContain("text-lg");
    expect(SECTION_HEADING.h2.text).toContain("font-semibold");

    expect(SECTION_HEADING.h3.container).toContain("bg-muted/20");
    expect(SECTION_HEADING.h3.text).toContain("text-base");

    expect(SECTION_HEADING.h4.text).toContain("text-muted-foreground");
  });

  it("keeps detail tables compact and visually grouped without a card shell", () => {
    expect(SURFACE_LAYOUT.detailTable.container).toContain("rounded-md");
    expect(SURFACE_LAYOUT.detailTable.container).toContain("border");
    expect(SURFACE_LAYOUT.detailTable.table).toContain("py-2");
    expect(SURFACE_LAYOUT.detailTable.label).toContain("text-muted-foreground");
  });

  it("uses shared spacing for diagnostic detail groups", () => {
    expect(SURFACE_LAYOUT.detailGroup.root).toContain("space-y-4");
    expect(SURFACE_LAYOUT.detailGroup.group).toContain("space-y-2");
  });
});

describe("shared surface contracts", () => {
  it("keeps modal widths and table modes closed and named", () => {
    expect(Object.keys(MODAL_LAYOUT.widths).sort()).toEqual(["full", "lg", "md", "sm", "xl"]);
    expect(TABLE_LAYOUT.responsiveModes).toEqual(["fit", "adaptive", "scroll"]);
    expect(TABLE_LAYOUT.defaultResponsiveMode).toBe("scroll");
  });
});

describe("settings field row tokens", () => {
  const sharedRowTokens = ["min-w-0", "w-full", "border-b", "border-border/55", "px-1", "py-3", "transition-colors"];

  it.each([
    ["row", SURFACE_LAYOUT.settingsField.row],
    ["rowInline", SURFACE_LAYOUT.settingsField.rowInline],
    ["rowSwitch", SURFACE_LAYOUT.settingsField.rowSwitch],
    ["formRow", SURFACE_LAYOUT.settingsField.formRow],
    ["readOnlyRow", SURFACE_LAYOUT.settingsField.readOnlyRow],
  ])("keeps the shared row treatment in %s", (_name, classes) => {
    const tokens = classes.split(/\s+/);
    for (const token of sharedRowTokens) {
      expect(tokens).toContain(token);
    }
  });

  it("applies focus-within background only to editable rows, not the read-only row", () => {
    expect(SURFACE_LAYOUT.settingsField.row).toContain("focus-within:bg-muted/30");
    expect(SURFACE_LAYOUT.settingsField.rowInline).toContain("focus-within:bg-muted/30");
    expect(SURFACE_LAYOUT.settingsField.rowSwitch).toContain("focus-within:bg-muted/30");
    expect(SURFACE_LAYOUT.settingsField.formRow).toContain("focus-within:bg-muted/30");
    expect(SURFACE_LAYOUT.settingsField.readOnlyRow).not.toContain("focus-within:bg-muted/30");
  });

  it("provides the shared destructive help color", () => {
    expect(SURFACE_LAYOUT.settingsField.helpDestructive).toBe("text-destructive");
  });
});

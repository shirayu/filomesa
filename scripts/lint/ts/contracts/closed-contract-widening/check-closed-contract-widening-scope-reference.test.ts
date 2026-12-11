import { describe, expect, it } from "vitest";
import { runCheckForContent } from "./check-closed-contract-widening-scope-reference";
import { RESOLVER_INVENTORY_ROWS } from "./inventory";
import { INTENTIONALLY_UNUSED_BOUNDARY_METADATA_UNAVAILABLE_REASONS } from "./inventory-required";
import { renderScopeReferenceMarkdown } from "./render-scope-reference";

const EXPECTED_CONTENT = renderScopeReferenceMarkdown(
  RESOLVER_INVENTORY_ROWS,
  INTENTIONALLY_UNUSED_BOUNDARY_METADATA_UNAVAILABLE_REASONS,
);

describe("closed contract widening scope reference", () => {
  it("reports no issue when the file matches the rendered inventory", () => {
    expect(runCheckForContent(EXPECTED_CONTENT, "docs/scope-reference.md")).toEqual([]);
  });

  it("reports a missing-artifact issue when the file does not exist", () => {
    const issues = runCheckForContent(undefined, "docs/scope-reference.md");
    expect(issues).toHaveLength(1);
    expect(issues[0]?.message).toContain("missing");
  });

  it("reports a stale-artifact issue when the file content diverges from the inventory", () => {
    const issues = runCheckForContent(`${EXPECTED_CONTENT}\nstray edit`, "docs/scope-reference.md");
    expect(issues).toHaveLength(1);
    expect(issues[0]?.message).toContain("stale");
  });
});

describe("renderScopeReferenceMarkdown", () => {
  it("groups every row under its own classification tier with a matching row count", () => {
    const rendered = renderScopeReferenceMarkdown(RESOLVER_INVENTORY_ROWS, []);
    const bySupported = RESOLVER_INVENTORY_ROWS.filter(
      (row) => row.expectation.classification === "supported_positive",
    );
    expect(rendered).toContain(`## Supported (\`supported_positive\`, ${bySupported.length} rows)`);
    for (const row of bySupported) {
      expect(rendered).toContain(`\`${row.scenario.id}\``);
    }
  });

  it("lists a metadata-unavailable row under its unavailable reason, not a rejection reason", () => {
    const rendered = renderScopeReferenceMarkdown(RESOLVER_INVENTORY_ROWS, []);
    expect(rendered).toContain("| `nested-object-path` | nested_object_property | nested_path |");
  });

  it("omits the unused-reasons section when none are provided", () => {
    const rendered = renderScopeReferenceMarkdown(RESOLVER_INVENTORY_ROWS, []);
    expect(rendered).not.toContain("intentionally unused today");
  });

  it("includes intentionally unused boundary-metadata-unavailable reasons with their note", () => {
    const rendered = renderScopeReferenceMarkdown(RESOLVER_INVENTORY_ROWS, [
      { reason: "unresolved", note: "example note" },
    ]);
    expect(rendered).toContain("| `unresolved` | example note |");
  });
});

import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { afterEach, describe, expect, it } from "vitest";
import { runCheck } from "./check-page-state-template";

const tempDirs: string[] = [];

const createPageFile = (content: string) => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "page-state-template-"));
  const filePath = path.join(dir, "frontend", "src", "pages", "example.tsx");
  fs.mkdirSync(path.dirname(filePath), { recursive: true });
  fs.writeFileSync(filePath, content, "utf8");
  tempDirs.push(dir);
  return dir;
};

describe("check-page-state-template", () => {
  afterEach(() => {
    for (const dir of tempDirs) {
      fs.rmSync(dir, { recursive: true, force: true });
    }
    tempDirs.length = 0;
  });

  it("fails on raw red text utilities", () => {
    const dir = createPageFile('export const Page = () => <p className="text-red-600">Error</p>;');

    const issues = runCheck(dir);

    expect(issues).toHaveLength(1);
    expect(issues[0]?.message).toContain("text-destructive");
  });

  it("fails on centered page state classes regardless of class order", () => {
    const dir = createPageFile('export const Page = () => <div className="h-64 justify-center flex items-center" />;');

    const issues = runCheck(dir);

    expect(issues).toHaveLength(1);
    expect(issues[0]?.message).toContain("PageState");
  });

  it("fails on centered page state classes inside cn calls", () => {
    const dir = createPageFile(
      'export const Page = () => <div className={cn("min-h-[calc(100vh-4rem)]", "flex", "items-center", "justify-center")} />;',
    );

    const issues = runCheck(dir);

    expect(issues).toHaveLength(1);
    expect(issues[0]?.message).toContain("PageState");
  });

  it("passes when PageState owns placement", () => {
    const dir = createPageFile('export const Page = () => <PageState variant="error">Error</PageState>;');

    expect(runCheck(dir)).toHaveLength(0);
  });

  it("fails on a raw colSpan TableCell used as a table state row", () => {
    const dir = createPageFile(
      'export const Page = () => <TableRow><TableCell colSpan={5} className="py-12 text-center">Loading</TableCell></TableRow>;',
    );

    const issues = runCheck(dir);

    expect(issues).toHaveLength(1);
    expect(issues[0]?.message).toContain("TableStateRow");
  });

  it("passes when TableStateRow owns the table state row", () => {
    const dir = createPageFile(
      'export const Page = () => <TableStateRow colSpan={5} variant="loading">Loading</TableStateRow>;',
    );

    expect(runCheck(dir)).toHaveLength(0);
  });

  it("passes on a regular data TableCell with colSpan but no state classes", () => {
    const dir = createPageFile(
      'export const Page = () => <TableCell colSpan={2} className="font-medium">Total</TableCell>;',
    );

    expect(runCheck(dir)).toHaveLength(0);
  });
});

import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { afterEach, describe, expect, it } from "vitest";
import { runCheck } from "./check-navigation-links";

const temporaryDirectories: string[] = [];

const writeSource = (source: string, fileName = "example.tsx"): string => {
  const rootDir = fs.mkdtempSync(path.join(os.tmpdir(), "navigation-links-"));
  temporaryDirectories.push(rootDir);
  const sourceDir = path.join(rootDir, "frontend", "src");
  fs.mkdirSync(sourceDir, { recursive: true });
  fs.writeFileSync(path.join(sourceDir, fileName), source);
  return rootDir;
};

afterEach(() => {
  for (const directory of temporaryDirectories.splice(0)) {
    fs.rmSync(directory, { recursive: true, force: true });
  }
});

describe("check-navigation-links", () => {
  it("rejects direct navigation from a button", () => {
    const rootDir = writeSource('<Button onClick={() => navigate("/chat")}>Chat</Button>');
    expect(runCheck(rootDir)).toHaveLength(1);
  });

  it("rejects navigation through a simple local handler", () => {
    const rootDir = writeSource(`
      const handleClick = () => confirmNavigation(() => navigate("/chat"));
      const Example = () => <button onClick={handleClick}>Chat</button>;
    `);
    expect(runCheck(rootDir)).toHaveLength(1);
  });

  it("allows links and non-navigation buttons", () => {
    const rootDir = writeSource(`
      const Example = () => (
        <>
          <Link to="/chat">Chat</Link>
          <Button onClick={() => setOpen(true)}>Open</Button>
        </>
      );
    `);
    expect(runCheck(rootDir)).toEqual([]);
  });

  it("rejects role button navigation through a local handler", () => {
    const rootDir = writeSource(`
      const handleClick = () => navigate("/chat/session-1");
      const Example = () => <div role="button" onClick={() => handleClick()}>Session</div>;
    `);
    expect(runCheck(rootDir)).toHaveLength(1);
  });

  it("rejects navigation through object property handlers", () => {
    const rootDir = writeSource(`
      const handlers = {
        open: () => navigate("/chat/session-1"),
      };
      const Example = () => <button onClick={() => handlers.open()}>Session</button>;
    `);
    expect(runCheck(rootDir)).toHaveLength(1);
  });

  it("does not loop forever on recursive handlers without navigation", () => {
    const rootDir = writeSource(`
      const first = () => second();
      const second = () => first();
      const Example = () => <button onClick={first}>Session</button>;
    `);
    expect(runCheck(rootDir)).toEqual([]);
  });

  it("rejects property access navigation from button-like components", () => {
    const rootDir = writeSource(`
      const Example = () => <IconButton onClick={() => router.navigate("/chat")}>Chat</IconButton>;
    `);
    expect(runCheck(rootDir)).toHaveLength(1);
  });

  it("rejects NavigationItem entries with onClick but no href", () => {
    const rootDir = writeSource(`
      const items: NavigationItem[] = [
        {
          label: "Execution",
          icon: ClipboardList,
          onClick: onOpenExecution,
        },
      ];
    `);
    expect(runCheck(rootDir)).toHaveLength(1);
  });

  it("rejects ReadonlyArray NavigationItem entries with shorthand onClick but no href", () => {
    const rootDir = writeSource(`
      const onOpenExecution = () => {};
      const items: ReadonlyArray<NavigationItem> = [
        {
          label: "Execution",
          icon: ClipboardList,
          onClick,
        },
      ];
    `);
    expect(runCheck(rootDir)).toHaveLength(1);
  });

  it("allows NavigationItem entries with href and onClick", () => {
    const rootDir = writeSource(`
      const items: NavigationItem[] = [
        {
          label: "Execution",
          icon: ClipboardList,
          href: "/chat#execution",
          onClick: onOpenExecution,
        },
      ];
    `);
    expect(runCheck(rootDir)).toEqual([]);
  });

  it("does not treat dynamic role values as role button navigation", () => {
    const rootDir = writeSource(`
      const buttonRole = "button";
      const Example = () => <div role={buttonRole} onClick={() => navigate("/chat")}>Chat</div>;
    `);
    expect(runCheck(rootDir)).toEqual([]);
  });

  it("ignores test fixtures", () => {
    const rootDir = writeSource('<button onClick={() => navigate("/chat")}>Chat</button>', "example.test.tsx");
    expect(runCheck(rootDir)).toEqual([]);
  });
});

import fs from "node:fs/promises";
import { tmpdir } from "node:os";
import path from "node:path";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { removeUnusedKeys } from "./json-operations.js";

describe("json-operations removeUnusedKeys", () => {
  let tempDir: string | undefined;

  beforeEach(() => {
    vi.spyOn(console, "log").mockImplementation(() => undefined);
  });

  afterEach(async () => {
    if (tempDir) {
      await fs.rm(tempDir, { recursive: true, force: true });
    }
  });

  it("removes unused keys and cleans up empty objects for matching prefixes", async () => {
    tempDir = await fs.mkdtemp(path.join(tmpdir(), "i18n-"));
    const translationDir = path.join(tempDir, "en");
    await fs.mkdir(path.join(translationDir, "chat"), { recursive: true });

    const rolesPath = path.join(translationDir, "chat", "roles.json");
    const labelsPath = path.join(translationDir, "chat", "labels.json");
    await fs.writeFile(rolesPath, `${JSON.stringify({ user: "User", admin: "Admin" }, null, 2)}\n`);
    await fs.writeFile(labelsPath, `${JSON.stringify({ nested: { child: "keep", orphan: "remove" } }, null, 2)}\n`);

    await removeUnusedKeys(["chat.roles.user", "chat.labels.nested.orphan"], translationDir);

    const roles = JSON.parse(await fs.readFile(rolesPath, "utf-8")) satisfies Record<string, unknown>;
    const labels = JSON.parse(await fs.readFile(labelsPath, "utf-8")) satisfies Record<string, unknown>;

    expect(roles).toEqual({ admin: "Admin" });
    expect(labels).toEqual({ nested: { child: "keep" } });
  });

  it("assigns keys using fallback matching when prefixes do not align exactly", async () => {
    tempDir = await fs.mkdtemp(path.join(tmpdir(), "i18n-"));
    const translationDir = path.join(tempDir, "en");
    await fs.mkdir(path.join(translationDir, "chat"), { recursive: true });

    const commonPath = path.join(translationDir, "chat", "common.json");
    const authPath = path.join(translationDir, "auth.json");
    await fs.writeFile(commonPath, `${JSON.stringify({ newChat: "New", title: "Title" }, null, 2)}\n`);
    await fs.writeFile(authPath, `${JSON.stringify({ login: "Login" }, null, 2)}\n`);

    await removeUnusedKeys(["chat.newChat", "chat.common.title"], translationDir);

    const common = JSON.parse(await fs.readFile(commonPath, "utf-8")) satisfies Record<string, unknown>;
    const auth = JSON.parse(await fs.readFile(authPath, "utf-8")) satisfies Record<string, unknown>;

    expect(common).toEqual({});
    expect(auth).toEqual({ login: "Login" });
  });

  it("does not fallback-match keys across top-level namespaces", async () => {
    tempDir = await fs.mkdtemp(path.join(tmpdir(), "i18n-"));
    const translationDir = path.join(tempDir, "en");
    await fs.mkdir(translationDir, { recursive: true });

    const errorPath = path.join(translationDir, "error.json");
    const userSettingsPath = path.join(translationDir, "userSettings.json");
    await fs.writeFile(errorPath, `${JSON.stringify({ chat: { searchFailed: "Search failed" } }, null, 2)}\n`);
    await fs.writeFile(
      userSettingsPath,
      `${JSON.stringify({ sections: { chat: "Chat Settings", display: "Display" } }, null, 2)}\n`,
    );

    await removeUnusedKeys(["userSettings.sections.chat"], translationDir);

    const error = JSON.parse(await fs.readFile(errorPath, "utf-8")) satisfies Record<string, unknown>;
    const userSettings = JSON.parse(await fs.readFile(userSettingsPath, "utf-8")) satisfies Record<string, unknown>;

    expect(error).toEqual({ chat: { searchFailed: "Search failed" } });
    expect(userSettings).toEqual({ sections: { display: "Display" } });
  });
});

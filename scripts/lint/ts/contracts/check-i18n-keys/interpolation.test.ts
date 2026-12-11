import { describe, expect, it } from "vitest";
import { extractKeysFromContent } from "./ast-parser.js";

describe("check-i18n-keys interpolation extraction", () => {
  it("captures static interpolation option keys for literal translation calls", () => {
    const code = `
      function Component(modelName) {
        return t("chat.models.releaseAllDescription", { model: modelName });
      }
    `;

    const extraction = extractKeysFromContent(code, "Component.tsx");

    expect(extraction.usages).toContainEqual(
      expect.objectContaining({
        key: "chat.models.releaseAllDescription",
        interpolation: { providedKeys: ["model"], isStatic: true },
      }),
    );
  });

  it("captures interpolation options for static template literal translation calls", () => {
    const code = `
      function Component() {
        return t(\`chat.models.releaseAllDescription\`);
      }
    `;

    const extraction = extractKeysFromContent(code, "Component.tsx");

    expect(extraction.usages).toContainEqual(
      expect.objectContaining({
        key: "chat.models.releaseAllDescription",
        isDynamic: false,
        interpolation: { providedKeys: [], isStatic: true },
      }),
    );
  });

  it("does not claim complete interpolation options when they contain a spread", () => {
    const code = `
      function Component(options) {
        return t("chat.models.releaseAllDescription", { ...options });
      }
    `;

    const extraction = extractKeysFromContent(code, "Component.tsx");

    expect(extraction.usages).toContainEqual(
      expect.objectContaining({
        key: "chat.models.releaseAllDescription",
        interpolation: { providedKeys: [], isStatic: false },
      }),
    );
  });

  it("does not treat dotted workflow template variables as i18n interpolation", () => {
    const code = `
      function Component() {
        return t("chat.parameters.workflows.dialog.notifyUserMessageTemplatePlaceholder");
      }
    `;

    const extraction = extractKeysFromContent(code, "Component.tsx");

    expect(extraction.usages).toContainEqual(
      expect.objectContaining({
        key: "chat.parameters.workflows.dialog.notifyUserMessageTemplatePlaceholder",
        interpolation: { providedKeys: [], isStatic: true },
      }),
    );
  });
});

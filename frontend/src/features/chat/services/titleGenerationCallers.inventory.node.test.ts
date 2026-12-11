import { readdirSync, readFileSync, statSync } from "node:fs";
import { join, relative, resolve } from "node:path";
import { describe, expect, it } from "vitest";
import callerFixture from "./titleGenerationCallers.fixture.json";

const frontendSourceRoot = resolve("frontend/src");
const callerPattern =
  /titleGenerationService\.(?:generateTitle|generateMultipleTitles)|useGenerateChatSessionTitle|useGenerateMultipleTitles/;

const productionSourceFiles = (directory: string): string[] =>
  readdirSync(directory).flatMap((name) => {
    const path = join(directory, name);
    const stat = statSync(path);
    if (stat.isDirectory()) return productionSourceFiles(path);
    if (!/\.(?:ts|tsx)$/.test(name) || /\.test\./.test(name)) return [];
    return callerPattern.test(readFileSync(path, "utf8")) ? [relative(resolve(), path).replaceAll("\\", "/")] : [];
  });

describe("title generation caller inventory", () => {
  it("keeps the reviewed production caller set and model-selection consumers closed", () => {
    const expectedSources = [...new Set(callerFixture.map((row) => row.productionSource))].sort();
    expect(productionSourceFiles(frontendSourceRoot).sort()).toEqual(expectedSources);

    for (const row of callerFixture) {
      const source = readFileSync(resolve(row.productionSource), "utf8");
      const contextSource = readFileSync(resolve(row.contextLimitSource), "utf8");
      const testConsumer = readFileSync(resolve(row.testConsumer), "utf8");
      expect(source, row.id).toContain(row.sourceMarker);
      expect(testConsumer, row.id).toContain(row.testName);
      expect(row.callingConsumer).toBeTruthy();
      expect(row.selectionExpectation).toBeTruthy();
      expect(row.contextLimitExpectation).toBeTruthy();
      expect(contextSource).toContain("title_generation_context_max_chars");
      expect(testConsumer).toContain(String(row.contextMaxChars));
    }
  });
});

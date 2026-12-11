import fs from "node:fs";
import path from "node:path";
import { describe, expect, it } from "vitest";
import { buildMessageId, buildSessionId, semanticTypeBuilderCases } from "@/test/utils/semantic-type-builders";

type SemanticTypeBuilderFixture = {
  type: string;
  fixture_label: string;
  fixture_value: string | number;
};

type SemanticTypeBuilderFixtureDocument = {
  brands: SemanticTypeBuilderFixture[];
};

type SemanticTypesArtifact = {
  frontend_brands: Array<{
    typescript_type: string;
  }>;
};

const artifactPath = path.resolve(process.cwd(), "config/schema/semantic-types.gen.json");
const semanticTypesArtifact: SemanticTypesArtifact = JSON.parse(fs.readFileSync(artifactPath, "utf8"));
const generatedFrontendBrandTypes = semanticTypesArtifact.frontend_brands.map(({ typescript_type }) => typescript_type);
const fixturePath = path.resolve(process.cwd(), "config/tests/semantic-type-builder-fixtures.json");
const fixtureDocument: SemanticTypeBuilderFixtureDocument = JSON.parse(fs.readFileSync(fixturePath, "utf8"));
const semanticTypeBuilderFixtures = fixtureDocument.brands;

const sorted = (values: readonly string[]): string[] => [...values].sort();

describe("semantic type test builders", () => {
  it("covers every generated frontend brand exactly once", () => {
    const exportedTypes = semanticTypeBuilderCases.map(({ type }) => type);
    const fixtureTypes = semanticTypeBuilderFixtures.map(({ type }) => type);

    expect(sorted(exportedTypes)).toEqual(sorted(generatedFrontendBrandTypes));
    expect(sorted(fixtureTypes)).toEqual(sorted(generatedFrontendBrandTypes));
    expect(new Set(exportedTypes)).toHaveLength(exportedTypes.length);
    expect(new Set(fixtureTypes)).toHaveLength(fixtureTypes.length);
  });

  it("matches independent literal fixtures for every builder", () => {
    for (const row of semanticTypeBuilderFixtures) {
      const builderCase = semanticTypeBuilderCases.find(({ type }) => type === row.type);
      if (!builderCase) {
        throw new Error(`Missing builder case for ${row.type}`);
      }

      expect(builderCase.build(row.fixture_label), row.type).toBe(row.fixture_value);
    }
  });

  it("keeps UUID values deterministic and domain-separated", () => {
    expect(buildSessionId("same-label")).toBe(buildSessionId("same-label"));
    expect(buildSessionId("same-label")).not.toBe(buildMessageId("same-label"));
  });

  it("accepts readable labels while routing construction through validation", () => {
    for (const builderCase of semanticTypeBuilderCases) {
      const fixture = semanticTypeBuilderFixtures.find(({ type }) => type === builderCase.type);
      if (!fixture) {
        throw new Error(`Missing builder fixture for ${builderCase.type}`);
      }

      const label = typeof fixture.fixture_value === "number" ? "37" : "readable label/fixture";
      expect(() => builderCase.build(label), builderCase.type).not.toThrow();
    }
  });

  it("does not hide unchecked assertions or trusted constructors in the builder module", () => {
    const source = fs.readFileSync(
      path.resolve(process.cwd(), "frontend/src/test/utils/semantic-type-builders.ts"),
      "utf8",
    );

    expect(source).not.toMatch(/\bas never\b|as unknown as|\btrusted[A-Z]/);
  });
});

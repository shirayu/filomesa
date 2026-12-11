import ts from "@typescript/typescript6";
import { afterEach, describe, expect, it } from "vitest";
import {
  actualWideningSummary,
  cleanupWideningFixtureTempDirs,
  expectWideningSummary,
  expressionByText,
  wideningFixtureProgram,
} from "./widening-harness";

afterEach(cleanupWideningFixtureTempDirs);

/**
 * Future support no-candidate resolver matrix. Advanced future-support rows and unsupported no-candidate rows live
 * in sibling files to stay under the scripts line-count limit.
 *
 * Each row has a fixture invariant test and an ordinary rejection regression.
 * Expected reasons are assertion data only; they are never fed into the resolver.
 */
describe("future support no-candidate matrix", () => {
  describe("generic alias instantiation such as Box<string>", () => {
    const source = `
      type Box<T> = { value: T };
      declare const source: Box<string>;
      const value: Box<string> = source;
    `;
    const fixture = wideningFixtureProgram(source);
    const selectedExpression = expressionByText(fixture.sourceFile, "source");

    it("fixture invariant: target type is a generic alias instantiated with string", () => {
      const { sourceFile } = fixture;
      const expression = expressionByText(sourceFile, "source");
      const declaration = expression.parent;
      if (!ts.isVariableDeclaration(declaration)) throw new Error("expected a variable declaration");
      if (!declaration.type || !ts.isTypeReferenceNode(declaration.type)) throw new Error("expected a type reference");
      expect(declaration.type.typeName.getText()).toBe("Box");
      expect(declaration.type.typeArguments?.[0]?.getText()).toBe("string");
    });

    it("rejected: generic alias instantiation is future support, not a candidate", () => {
      const actual = actualWideningSummary(selectedExpression, { checker: fixture.checker, program: fixture.program });
      expectWideningSummary(actual, {
        kind: "rejected",
        summary: {
          expressionText: "source",
          source: "variable_initializer",
          reason: "future_generic_alias_graph",
        },
      });
    });
  });

  describe("wrapped generic alias such as type StringBox = Box<string>", () => {
    const source = `
      type Box<T> = { value: T };
      type StringBox = Box<string>;
      declare const source: StringBox;
      const value: StringBox = source;
    `;
    const fixture = wideningFixtureProgram(source);
    const selectedExpression = expressionByText(fixture.sourceFile, "source");

    it("fixture invariant: target type is a non-generic alias wrapping a generic instantiation", () => {
      const { sourceFile } = fixture;
      const expression = expressionByText(sourceFile, "source");
      const declaration = expression.parent;
      if (!ts.isVariableDeclaration(declaration)) throw new Error("expected a variable declaration");
      expect(declaration.type?.getText()).toBe("StringBox");
      const alias = sourceFile.statements.find(
        (statement): statement is ts.TypeAliasDeclaration =>
          ts.isTypeAliasDeclaration(statement) && statement.name.text === "StringBox",
      );
      if (!alias || !ts.isTypeReferenceNode(alias.type)) throw new Error("expected alias wrapping a type reference");
      expect(alias.type.typeArguments?.[0]?.getText()).toBe("string");
    });

    it("rejected: wrapped generic alias is future support, not a candidate", () => {
      const actual = actualWideningSummary(selectedExpression, { checker: fixture.checker, program: fixture.program });
      expectWideningSummary(actual, {
        kind: "rejected",
        summary: {
          expressionText: "source",
          source: "variable_initializer",
          reason: "future_wrapped_generic_alias_graph",
        },
      });
    });
  });

  describe("conditional alias such as Conditional<true>", () => {
    const source = `
      type Conditional<T> = T extends true ? string : number;
      declare const source: Conditional<true>;
      const value: Conditional<true> = source;
    `;
    const fixture = wideningFixtureProgram(source);
    const selectedExpression = expressionByText(fixture.sourceFile, "source");

    it("fixture invariant: target type is a conditional alias instantiation", () => {
      const { sourceFile } = fixture;
      const expression = expressionByText(sourceFile, "source");
      const declaration = expression.parent;
      if (!ts.isVariableDeclaration(declaration)) throw new Error("expected a variable declaration");
      if (!declaration.type || !ts.isTypeReferenceNode(declaration.type)) throw new Error("expected a type reference");
      const alias = sourceFile.statements.find(
        (statement): statement is ts.TypeAliasDeclaration =>
          ts.isTypeAliasDeclaration(statement) && statement.name.text === "Conditional",
      );
      if (!alias || !ts.isConditionalTypeNode(alias.type)) throw new Error("expected a conditional alias");
      expect(declaration.type.typeArguments?.[0]?.getText()).toBe("true");
    });

    it("rejected: conditional alias is future support, not a candidate", () => {
      const actual = actualWideningSummary(selectedExpression, { checker: fixture.checker, program: fixture.program });
      expectWideningSummary(actual, {
        kind: "rejected",
        summary: {
          expressionText: "source",
          source: "variable_initializer",
          reason: "future_conditional_alias_graph",
        },
      });
    });
  });

  describe("non-generic wrapper around conditional alias", () => {
    const source = `
      type Conditional<T> = T extends true ? string : number;
      type WrappedConditional = Conditional<true>;
      declare const source: WrappedConditional;
      const value: WrappedConditional = source;
    `;
    const fixture = wideningFixtureProgram(source);
    const selectedExpression = expressionByText(fixture.sourceFile, "source");

    it("fixture invariant: target type is a non-generic alias wrapping a conditional instantiation", () => {
      const { sourceFile } = fixture;
      const expression = expressionByText(sourceFile, "source");
      const declaration = expression.parent;
      if (!ts.isVariableDeclaration(declaration)) throw new Error("expected a variable declaration");
      expect(declaration.type?.getText()).toBe("WrappedConditional");
      const alias = sourceFile.statements.find(
        (statement): statement is ts.TypeAliasDeclaration =>
          ts.isTypeAliasDeclaration(statement) && statement.name.text === "WrappedConditional",
      );
      if (!alias || !ts.isTypeReferenceNode(alias.type)) throw new Error("expected a wrapper alias");
      expect(alias.type.typeName.getText()).toBe("Conditional");
    });

    it("rejected: wrapped conditional alias is future support, not a candidate", () => {
      const actual = actualWideningSummary(selectedExpression, { checker: fixture.checker, program: fixture.program });
      expectWideningSummary(actual, {
        kind: "rejected",
        summary: {
          expressionText: "source",
          source: "variable_initializer",
          reason: "future_wrapped_conditional_alias_graph",
        },
      });
    });
  });

  describe("mapped type graph", () => {
    const source = `
      type Flags<T extends string> = { [K in T]: string };
      declare const source: Flags<"role">;
      const value: Flags<"role"> = source;
    `;
    const fixture = wideningFixtureProgram(source);
    const selectedExpression = expressionByText(fixture.sourceFile, "source");

    it("fixture invariant: target type is a mapped type instantiation", () => {
      const { sourceFile } = fixture;
      const expression = expressionByText(sourceFile, "source");
      const alias = sourceFile.statements.find(
        (statement): statement is ts.TypeAliasDeclaration =>
          ts.isTypeAliasDeclaration(statement) && statement.name.text === "Flags",
      );
      if (!alias || !ts.isMappedTypeNode(alias.type)) throw new Error("expected a mapped type alias");
      const declaration = expression.parent;
      if (!ts.isVariableDeclaration(declaration)) throw new Error("expected a variable declaration");
      if (!declaration.type || !ts.isTypeReferenceNode(declaration.type))
        throw new Error("expected a mapped type reference");
    });

    it("rejected: mapped type graph is future support, not a candidate", () => {
      const actual = actualWideningSummary(selectedExpression, { checker: fixture.checker, program: fixture.program });
      expectWideningSummary(actual, {
        kind: "rejected",
        summary: {
          expressionText: "source",
          source: "variable_initializer",
          reason: "future_mapped_type_graph",
        },
      });
    });
  });

  describe("indexed access graph", () => {
    const source = `
      interface Options {
        role: string;
      }
      declare const source: Options["role"];
      const value: Options["role"] = source;
    `;
    const fixture = wideningFixtureProgram(source);
    const selectedExpression = expressionByText(fixture.sourceFile, "source");

    it("fixture invariant: target type is an indexed access type", () => {
      const { sourceFile } = fixture;
      const expression = expressionByText(sourceFile, "source");
      const declaration = expression.parent;
      if (!ts.isVariableDeclaration(declaration)) throw new Error("expected a variable declaration");
      if (!declaration.type || !ts.isIndexedAccessTypeNode(declaration.type)) {
        throw new Error("expected an indexed access type");
      }
      expect(declaration.type.objectType.getText()).toBe("Options");
      expect(declaration.type.indexType.getText()).toBe('"role"');
    });

    it("rejected: indexed access graph is future support, not a candidate", () => {
      const actual = actualWideningSummary(selectedExpression, { checker: fixture.checker, program: fixture.program });
      expectWideningSummary(actual, {
        kind: "rejected",
        summary: {
          expressionText: "source",
          source: "variable_initializer",
          reason: "future_indexed_access_graph",
        },
      });
    });
  });

  describe("utility type graph", () => {
    const source = `
      interface Options {
        role: string;
      }
      declare const source: Pick<Options, "role">["role"];
      const value: Pick<Options, "role">["role"] = source;
    `;
    const fixture = wideningFixtureProgram(source);
    const selectedExpression = expressionByText(fixture.sourceFile, "source");

    it("fixture invariant: target type is derived through a utility type", () => {
      const { sourceFile } = fixture;
      const expression = expressionByText(sourceFile, "source");
      const declaration = expression.parent;
      if (!ts.isVariableDeclaration(declaration)) throw new Error("expected a variable declaration");
      if (!declaration.type || !ts.isIndexedAccessTypeNode(declaration.type)) {
        throw new Error("expected an indexed access over a utility type");
      }
      if (!ts.isTypeReferenceNode(declaration.type.objectType)) throw new Error("expected a utility type reference");
      expect(declaration.type.objectType.typeName.getText()).toBe("Pick");
    });

    it("rejected: utility type graph is future support, not a candidate", () => {
      const actual = actualWideningSummary(selectedExpression, { checker: fixture.checker, program: fixture.program });
      expectWideningSummary(actual, {
        kind: "rejected",
        summary: {
          expressionText: "source",
          source: "variable_initializer",
          reason: "future_utility_type_graph",
        },
      });
    });
  });
});

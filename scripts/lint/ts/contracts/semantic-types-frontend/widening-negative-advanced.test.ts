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
 * Advanced future support no-candidate rows split from the main future
 * support matrix to keep scripts test files under the line-count limit.
 */
describe("advanced future support no-candidate matrix", () => {
  describe("conditional props extraction alias", () => {
    const source = `
      declare function Component(props: { role: string }): null;
      type Extracted<C extends (props: never) => unknown> = C extends (props: infer P) => unknown ? P : never;
      declare const source: Extracted<typeof Component>;
      const value: Extracted<typeof Component> = source;
    `;
    const fixture = wideningFixtureProgram(source);
    const selectedExpression = expressionByText(fixture.sourceFile, "source");

    it("fixture invariant: target type is extracted through a generic conditional alias", () => {
      const { sourceFile } = fixture;
      const expression = expressionByText(sourceFile, "source");
      const alias = sourceFile.statements.find(
        (statement): statement is ts.TypeAliasDeclaration =>
          ts.isTypeAliasDeclaration(statement) && statement.name.text === "Extracted",
      );
      if (!alias || !ts.isConditionalTypeNode(alias.type)) throw new Error("expected a conditional extraction alias");
      const declaration = expression.parent;
      if (!ts.isVariableDeclaration(declaration)) throw new Error("expected a variable declaration");
      if (!declaration.type || !ts.isTypeReferenceNode(declaration.type))
        throw new Error("expected extracted props reference");
      expect(declaration.type.typeArguments?.[0]?.getText()).toBe("typeof Component");
    });

    it("rejected: conditional props extraction is future support, not a candidate", () => {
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

  describe("concrete leaf property inside generic owner object graph", () => {
    const source = `
      declare const source: string;
      declare function accept<T>(options: { role: T }): void;
      accept({ role: source });
    `;
    const fixture = wideningFixtureProgram(source);
    const selectedExpression = expressionByText(fixture.sourceFile, "source");

    it("fixture invariant: leaf property is concrete but the owner object graph is generic", () => {
      const { sourceFile } = fixture;
      const expression = expressionByText(sourceFile, "source");
      const property = expression.parent;
      if (!ts.isPropertyAssignment(property)) throw new Error("expected a property assignment");
      expect(property.name.getText()).toBe("role");
      const declaration = sourceFile.statements.find(ts.isFunctionDeclaration);
      if (declaration?.typeParameters?.length !== 1) throw new Error("expected a generic owner object");
    });

    it("rejected: concrete leaf inside generic owner graph is future support, not a candidate", () => {
      const actual = actualWideningSummary(selectedExpression, { checker: fixture.checker, program: fixture.program });
      expectWideningSummary(actual, {
        kind: "rejected",
        summary: {
          expressionText: "source",
          source: "object_property",
          reason: "future_generic_owner_object_graph",
        },
      });
    });
  });

  describe("concrete leaf property inside conditional owner object graph", () => {
    const source = `
      type Conditional<T> = T extends string ? string : never;
      declare function accept<T>(options: { role: Conditional<T> }): void;
      function forward<T>(input: Conditional<T>): void { accept({ role: input }); }
    `;
    const fixture = wideningFixtureProgram(source);
    const selectedExpression = expressionByText(fixture.sourceFile, "input");

    it("fixture invariant: leaf property is concrete but the owner object graph is conditional", () => {
      const { sourceFile } = fixture;
      const expression = expressionByText(sourceFile, "input");
      const property = expression.parent;
      if (!ts.isPropertyAssignment(property)) throw new Error("expected a property assignment");
      expect(property.name.getText()).toBe("role");
      const alias = sourceFile.statements.find(
        (statement): statement is ts.TypeAliasDeclaration =>
          ts.isTypeAliasDeclaration(statement) && statement.name.text === "Conditional",
      );
      if (!alias || !ts.isConditionalTypeNode(alias.type)) throw new Error("expected a conditional leaf alias");
    });

    it("rejected: concrete leaf inside conditional owner graph is future support, not a candidate", () => {
      const actual = actualWideningSummary(selectedExpression, { checker: fixture.checker, program: fixture.program });
      expectWideningSummary(actual, {
        kind: "rejected",
        summary: {
          expressionText: "input",
          source: "object_property",
          reason: "future_conditional_owner_object_graph",
        },
      });
    });
  });

  describe("complex inference-derived callback target", () => {
    const source = `
      declare const source: string;
      declare function accept<T>(callback: (value: T) => T): void;
      accept(() => source);
    `;
    const fixture = wideningFixtureProgram(source);
    const selectedExpression = expressionByText(fixture.sourceFile, "source");

    it("fixture invariant: callback target type is inference-derived from a generic call site", () => {
      const { sourceFile } = fixture;
      const expression = expressionByText(sourceFile, "source");
      const arrow = expression.parent;
      if (!ts.isArrowFunction(arrow)) throw new Error("expected an arrow callback");
      const call = arrow.parent;
      if (!ts.isCallExpression(call)) throw new Error("expected callback passed to a call");
      const declaration = sourceFile.statements.find(ts.isFunctionDeclaration);
      if (declaration?.typeParameters?.length !== 1) {
        throw new Error("expected a generic callback target declaration");
      }
    });

    it("rejected: inference-derived callback target is future support, not a candidate", () => {
      const actual = actualWideningSummary(selectedExpression, { checker: fixture.checker, program: fixture.program });
      expectWideningSummary(actual, {
        kind: "rejected",
        summary: {
          expressionText: "source",
          source: "callback_return",
          reason: "future_inference_derived_callback",
        },
      });
    });
  });
});

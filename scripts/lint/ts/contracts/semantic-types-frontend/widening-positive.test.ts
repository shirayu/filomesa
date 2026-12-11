import ts from "@typescript/typescript6";
import { afterEach, describe, expect, it } from "vitest";
import {
  actualWideningSummary,
  allowWideningFixtureCallCount,
  cleanupWideningFixtureTempDirs,
  expectWideningSummary,
  expressionByText,
  wideningFixtureProgram,
} from "./widening-harness";

// 9 independent single-case fixtures; each has a distinct direct-origin source, not a shared inventory.
allowWideningFixtureCallCount(12, "9 independent supported positive fixtures, not a shared inventory");

afterEach(cleanupWideningFixtureTempDirs);

/**
 * Supported positive resolver matrix, direct origin rows. Owner/leaf evidence and non_generic_alias origin rows
 * live in `widening-positive-alias.test.ts` to stay
 * under the scripts line-count limit.
 *
 * Each row has a fixture invariant test and an ordinary resolver regression.
 */
describe("07-supported positive matrix: direct origin", () => {
  describe("direct generated runtime member source", () => {
    const source = `
      declare const GeneratedEnum: { readonly VALUE: string };
      const value: string = GeneratedEnum.VALUE;
    `;
    const fixture = wideningFixtureProgram(source);
    const selectedExpression = expressionByText(fixture.sourceFile, "GeneratedEnum.VALUE");

    it("fixture invariant: expression is a property access on a const object", () => {
      const { sourceFile } = fixture;
      const expression = expressionByText(sourceFile, "GeneratedEnum.VALUE");
      if (!ts.isPropertyAccessExpression(expression)) throw new Error("expected a property access expression");
      expect(expression.expression.getText()).toBe("GeneratedEnum");
      expect(expression.name.getText()).toBe("VALUE");
      if (!ts.isVariableDeclaration(expression.parent)) throw new Error("expected a variable initializer");
      expect(expression.parent.initializer).toBe(expression);
    });

    it("candidate: direct property access widens to raw string", () => {
      const actual = actualWideningSummary(selectedExpression, { checker: fixture.checker, program: fixture.program });
      expectWideningSummary(actual, {
        kind: "candidate",
        summary: {
          expressionText: "GeneratedEnum.VALUE",
          source: "variable_initializer",
          origin: "direct",
        },
      });
    });
  });

  describe("aliased generated runtime import source", () => {
    const source = `
      declare const GeneratedEnum: { readonly VALUE: string };
      const Aliased = GeneratedEnum;
      const value: string = Aliased.VALUE;
    `;
    const fixture = wideningFixtureProgram(source);
    const selectedExpression = expressionByText(fixture.sourceFile, "Aliased.VALUE");

    it("fixture invariant: expression is a property access on an aliased binding", () => {
      const { sourceFile } = fixture;
      const expression = expressionByText(sourceFile, "Aliased.VALUE");
      if (!ts.isPropertyAccessExpression(expression)) throw new Error("expected a property access expression");
      expect(expression.expression.getText()).toBe("Aliased");
      if (!ts.isVariableDeclaration(expression.parent)) throw new Error("expected a variable initializer");
      expect(expression.parent.name.getText()).toBe("value");
    });

    it("candidate: aliased property access widens to raw string", () => {
      const actual = actualWideningSummary(selectedExpression, { checker: fixture.checker, program: fixture.program });
      expectWideningSummary(actual, {
        kind: "candidate",
        summary: {
          expressionText: "Aliased.VALUE",
          source: "variable_initializer",
          origin: "direct",
        },
      });
    });
  });

  describe("direct variable initializer to raw string target", () => {
    const source = `
      declare const source: string;
      const value: string = source;
    `;
    const fixture = wideningFixtureProgram(source);
    const selectedExpression = expressionByText(fixture.sourceFile, "source");

    it("fixture invariant: expression initializes a raw string variable", () => {
      const { sourceFile } = fixture;
      const expression = expressionByText(sourceFile, "source");
      const declaration = expression.parent;
      if (!ts.isVariableDeclaration(declaration)) throw new Error("expected a variable declaration");
      expect(declaration.initializer).toBe(expression);
      expect(declaration.type?.getText()).toBe("string");
    });

    it("candidate: variable initializer widens to raw string", () => {
      const actual = actualWideningSummary(selectedExpression, { checker: fixture.checker, program: fixture.program });
      expectWideningSummary(actual, {
        kind: "candidate",
        summary: {
          expressionText: "source",
          source: "variable_initializer",
          origin: "direct",
        },
      });
    });
  });

  describe("simple assignment rhs to raw string target", () => {
    const source = `
      declare const source: string;
      let value: string;
      value = source;
    `;
    const fixture = wideningFixtureProgram(source);
    const selectedExpression = expressionByText(fixture.sourceFile, "source");

    it("fixture invariant: expression is the rhs of a simple assignment", () => {
      const { sourceFile } = fixture;
      const expression = expressionByText(sourceFile, "source");
      const assignment = expression.parent;
      if (!ts.isBinaryExpression(assignment)) throw new Error("expected an assignment expression");
      expect(assignment.right).toBe(expression);
      expect(assignment.left.getText()).toBe("value");
      expect(assignment.operatorToken.kind).toBe(ts.SyntaxKind.EqualsToken);
    });

    it("candidate: assignment rhs widens to raw string", () => {
      const actual = actualWideningSummary(selectedExpression, { checker: fixture.checker, program: fixture.program });
      expectWideningSummary(actual, {
        kind: "candidate",
        summary: {
          expressionText: "source",
          source: "assignment_rhs",
          origin: "direct",
        },
      });
    });
  });

  describe("direct function return with concrete raw primitive return annotation", () => {
    const source = `
      declare const source: string;
      function read(): string {
        return source;
      }
    `;
    const fixture = wideningFixtureProgram(source);
    const selectedExpression = expressionByText(fixture.sourceFile, "source");

    it("fixture invariant: expression is the argument of a return statement", () => {
      const { sourceFile } = fixture;
      const expression = expressionByText(sourceFile, "source");
      const statement = expression.parent;
      if (!ts.isReturnStatement(statement)) throw new Error("expected a return statement");
      expect(statement.expression).toBe(expression);
    });

    it("candidate: return statement widens to raw string", () => {
      const actual = actualWideningSummary(selectedExpression, { checker: fixture.checker, program: fixture.program });
      expectWideningSummary(actual, {
        kind: "candidate",
        summary: {
          expressionText: "source",
          source: "return_statement",
          origin: "direct",
        },
      });
    });
  });

  describe("direct arrow expression body with concrete raw primitive return annotation", () => {
    const source = `
      declare const source: string;
      const read = (): string => source;
    `;
    const fixture = wideningFixtureProgram(source);
    const selectedExpression = expressionByText(fixture.sourceFile, "source");

    it("fixture invariant: expression is the body of an arrow function", () => {
      const { sourceFile } = fixture;
      const expression = expressionByText(sourceFile, "source");
      const arrow = expression.parent;
      if (!ts.isArrowFunction(arrow)) throw new Error("expected an arrow function");
      expect(arrow.body).toBe(expression);
      expect(arrow.type?.getText()).toBe("string");
    });

    it("candidate: arrow expression body widens to raw string", () => {
      const actual = actualWideningSummary(selectedExpression, { checker: fixture.checker, program: fixture.program });
      expectWideningSummary(actual, {
        kind: "candidate",
        summary: {
          expressionText: "source",
          source: "arrow_expression_body",
          origin: "direct",
        },
      });
    });
  });

  describe("direct call argument bound to concrete raw primitive parameter", () => {
    const source = `
      declare const source: string;
      declare function accept(value: string): void;
      accept(source);
    `;
    const fixture = wideningFixtureProgram(source);
    const selectedExpression = expressionByText(fixture.sourceFile, "source");

    it("fixture invariant: expression is a direct call argument", () => {
      const { sourceFile } = fixture;
      const expression = expressionByText(sourceFile, "source");
      const call = expression.parent;
      if (!ts.isCallExpression(call)) throw new Error("expected a call expression");
      expect(call.expression.getText()).toBe("accept");
      expect(call.arguments[0]).toBe(expression);
    });

    it("candidate: call argument widens to raw string", () => {
      const actual = actualWideningSummary(selectedExpression, { checker: fixture.checker, program: fixture.program });
      expectWideningSummary(actual, {
        kind: "candidate",
        summary: {
          boundaryMetadata: { kind: "exact", boundaryKind: "call_parameter" },
          expressionText: "source",
          source: "call_argument",
          origin: "direct",
        },
      });
    });
  });

  describe("supported spread argument into concrete rest element target", () => {
    const source = `
      declare const values: string[];
      declare function acceptsRest(...items: string[]): void;
      acceptsRest(...values);
    `;
    const fixture = wideningFixtureProgram(source);
    const selectedExpression = expressionByText(fixture.sourceFile, "...values");

    it("fixture invariant: expression is a spread element into a rest parameter", () => {
      const { sourceFile } = fixture;
      const expression = expressionByText(sourceFile, "...values");
      if (!ts.isSpreadElement(expression)) throw new Error("expected a spread element");
      const call = expression.parent;
      if (!ts.isCallExpression(call)) throw new Error("expected a call expression");
      expect(call.expression.getText()).toBe("acceptsRest");
      expect(call.arguments[0]).toBe(expression);
    });

    it("candidate: spread-to-rest argument widens to raw string without reviewed-boundary metadata", () => {
      const actual = actualWideningSummary(selectedExpression, { checker: fixture.checker, program: fixture.program });
      expectWideningSummary(actual, {
        kind: "candidate",
        summary: {
          boundaryMetadata: { kind: "unavailable", reason: "rest_parameter" },
          expressionText: "...values",
          source: "spread_to_rest_argument",
          origin: "direct",
        },
      });
    });
  });

  describe("direct object type literal top-level concrete property", () => {
    const source = `
      declare const source: string;
      declare function accept(options: { role: string }): void;
      accept({ role: source });
    `;
    const fixture = wideningFixtureProgram(source);
    const selectedExpression = expressionByText(fixture.sourceFile, "source");

    it("fixture invariant: expression initializes a top-level object literal property", () => {
      const { sourceFile } = fixture;
      const expression = expressionByText(sourceFile, "source");
      const property = expression.parent;
      if (!ts.isPropertyAssignment(property)) throw new Error("expected a property assignment");
      expect(property.initializer).toBe(expression);
      expect(property.name.getText()).toBe("role");
      const objectLiteral = property.parent;
      if (!ts.isObjectLiteralExpression(objectLiteral)) throw new Error("expected an object literal");
      if (!ts.isCallExpression(objectLiteral.parent)) throw new Error("expected a direct call argument object");
    });

    it("candidate: object type literal property widens to raw string", () => {
      const actual = actualWideningSummary(selectedExpression, { checker: fixture.checker, program: fixture.program });
      expectWideningSummary(actual, {
        kind: "candidate",
        summary: {
          boundaryMetadata: { kind: "exact", boundaryKind: "object_property" },
          expressionText: "source",
          source: "object_property",
          origin: "direct",
          ownerEvidence: "direct",
          leafEvidence: "direct",
        },
      });
    });
  });
});

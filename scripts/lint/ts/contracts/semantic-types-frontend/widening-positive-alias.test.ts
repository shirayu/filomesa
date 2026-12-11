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
 * Supported positive resolver matrix, owner/leaf evidence and non_generic_alias origin rows. Direct origin rows
 * live in `widening-positive.test.ts` to stay under
 * the scripts line-count limit.
 *
 * Each row has a fixture invariant test and an ordinary resolver regression.
 */
describe("07-supported positive matrix: owner/leaf and alias origin", () => {
  describe("direct top-level property with a non-generic leaf alias", () => {
    const source = `
      type Alias = string;
      declare const source: Alias;
      declare function accept(options: { role: Alias }): void;
      accept({ role: source });
    `;
    const fixture = wideningFixtureProgram(source);
    const selectedExpression = expressionByText(fixture.sourceFile, "source");

    it("fixture invariant: expression initializes a property typed by a non-generic leaf alias", () => {
      const { sourceFile } = fixture;
      const expression = expressionByText(sourceFile, "source");
      const property = expression.parent;
      if (!ts.isPropertyAssignment(property)) throw new Error("expected a property assignment");
      expect(property.name.getText()).toBe("role");
      const alias = sourceFile.statements.find(
        (statement): statement is ts.TypeAliasDeclaration =>
          ts.isTypeAliasDeclaration(statement) && statement.name.text === "Alias",
      );
      if (!alias) throw new Error("expected a non-generic leaf alias");
      expect(alias.type.getText()).toBe("string");
    });

    it("candidate: non-generic leaf alias property widens to raw string", () => {
      const actual = actualWideningSummary(selectedExpression, { checker: fixture.checker, program: fixture.program });
      expectWideningSummary(actual, {
        kind: "candidate",
        summary: {
          boundaryMetadata: { kind: "exact", boundaryKind: "object_property" },
          expressionText: "source",
          source: "object_property",
          origin: "non_generic_alias",
          ownerEvidence: "direct",
          leafEvidence: "non_generic_alias",
        },
      });
    });
  });

  describe("plain JSX component with direct concrete props object", () => {
    const source = `
      declare const source: string;
      declare function Component(props: { role: string }): null;
      const element = <Component role={source} />;
    `;
    const fixture = wideningFixtureProgram(source);
    const selectedExpression = expressionByText(fixture.sourceFile, "source");

    it("fixture invariant: expression is a plain identifier JSX component prop", () => {
      const { sourceFile } = fixture;
      const expression = expressionByText(sourceFile, "source");
      if (!ts.isJsxExpression(expression.parent)) throw new Error("expected a JSX expression container");
      const attribute = expression.parent.parent;
      if (!ts.isJsxAttribute(attribute)) throw new Error("expected a JSX attribute");
      expect(attribute.name.getText()).toBe("role");
      const element = attribute.parent.parent;
      if (!ts.isJsxSelfClosingElement(element)) throw new Error("expected a self-closing JSX element");
      expect(ts.isIdentifier(element.tagName)).toBe(true);
      expect(element.tagName.getText()).toBe("Component");
    });

    it("candidate: direct JSX prop widens to raw string", () => {
      const actual = actualWideningSummary(selectedExpression, { checker: fixture.checker, program: fixture.program });
      expectWideningSummary(actual, {
        kind: "candidate",
        summary: {
          boundaryMetadata: { kind: "exact", boundaryKind: "jsx_prop" },
          expressionText: "source",
          origin: "direct",
          source: "jsx_prop",
        },
      });
    });
  });

  describe("plain JSX component with direct non-generic props alias", () => {
    const source = `
      type ComponentProps = { role: string };
      declare const source: string;
      declare function Component(props: ComponentProps): null;
      const element = <Component role={source} />;
    `;
    const fixture = wideningFixtureProgram(source);
    const selectedExpression = expressionByText(fixture.sourceFile, "source");

    it("fixture invariant: expression is a JSX prop typed by a non-generic props alias", () => {
      const { sourceFile } = fixture;
      const expression = expressionByText(sourceFile, "source");
      if (!ts.isJsxExpression(expression.parent)) throw new Error("expected a JSX expression container");
      const attribute = expression.parent.parent;
      if (!ts.isJsxAttribute(attribute)) throw new Error("expected a JSX attribute");
      const element = attribute.parent.parent;
      if (!ts.isJsxSelfClosingElement(element)) throw new Error("expected a self-closing JSX element");
      expect(ts.isIdentifier(element.tagName)).toBe(true);
      const alias = sourceFile.statements.find(
        (statement): statement is ts.TypeAliasDeclaration =>
          ts.isTypeAliasDeclaration(statement) && statement.name.text === "ComponentProps",
      );
      if (!alias || !ts.isTypeLiteralNode(alias.type)) throw new Error("expected a non-generic props alias");
    });

    it("candidate: non-generic props alias JSX prop widens to raw string", () => {
      const actual = actualWideningSummary(selectedExpression, { checker: fixture.checker, program: fixture.program });
      expectWideningSummary(actual, {
        kind: "candidate",
        summary: {
          boundaryMetadata: { kind: "exact", boundaryKind: "jsx_prop" },
          expressionText: "source",
          source: "jsx_prop",
          origin: "direct",
        },
      });
    });
  });

  describe("callback block return bound to direct concrete () => string parameter", () => {
    const source = `
      declare const source: string;
      declare function accept(callback: () => string): void;
      accept((): string => {
        return source;
      });
    `;
    const fixture = wideningFixtureProgram(source);
    const selectedExpression = expressionByText(fixture.sourceFile, "source");

    it("fixture invariant: expression is a return statement inside a callback bound to a concrete () => string parameter", () => {
      const { sourceFile } = fixture;
      const expression = expressionByText(sourceFile, "source");
      const statement = expression.parent;
      if (!ts.isReturnStatement(statement)) throw new Error("expected a return statement");
      const block = statement.parent;
      if (!ts.isBlock(block)) throw new Error("expected a callback block");
      const arrow = block.parent;
      if (!ts.isArrowFunction(arrow)) throw new Error("expected an arrow callback");
      const call = arrow.parent;
      if (!ts.isCallExpression(call)) throw new Error("expected callback passed to a call");
      expect(call.expression.getText()).toBe("accept");
    });

    it("candidate: callback block return widens to raw string", () => {
      const actual = actualWideningSummary(selectedExpression, { checker: fixture.checker, program: fixture.program });
      expectWideningSummary(actual, {
        kind: "candidate",
        summary: {
          expressionText: "source",
          source: "callback_return",
          origin: "direct",
        },
      });
    });
  });

  describe("callback expression body bound to direct concrete () => string parameter", () => {
    const source = `
      declare const source: string;
      declare function accept(callback: () => string): void;
      accept((): string => source);
    `;
    const fixture = wideningFixtureProgram(source);
    const selectedExpression = expressionByText(fixture.sourceFile, "source");

    it("fixture invariant: expression is the expression body of a callback bound to a concrete () => string parameter", () => {
      const { sourceFile } = fixture;
      const expression = expressionByText(sourceFile, "source");
      const arrow = expression.parent;
      if (!ts.isArrowFunction(arrow)) throw new Error("expected an arrow callback");
      expect(arrow.body).toBe(expression);
      const call = arrow.parent;
      if (!ts.isCallExpression(call)) throw new Error("expected callback passed to a call");
      expect(call.expression.getText()).toBe("accept");
    });

    it("candidate: callback expression body widens to raw string", () => {
      const actual = actualWideningSummary(selectedExpression, { checker: fixture.checker, program: fixture.program });
      expectWideningSummary(actual, {
        kind: "candidate",
        summary: {
          expressionText: "source",
          source: "callback_return",
          origin: "direct",
        },
      });
    });
  });

  describe("non-generic concrete alias chain widens with non_generic_alias origin", () => {
    const source = `
      type Alias = string;
      type Alias2 = Alias;
      declare const source: Alias2;
      const value: Alias2 = source;
    `;
    const fixture = wideningFixtureProgram(source);
    const selectedExpression = expressionByText(fixture.sourceFile, "source");

    it("fixture invariant: expression initializes a variable typed by a two-level non-generic alias chain", () => {
      const { sourceFile } = fixture;
      const expression = expressionByText(sourceFile, "source");
      const declaration = expression.parent;
      if (!ts.isVariableDeclaration(declaration)) throw new Error("expected a variable declaration");
      expect(declaration.type?.getText()).toBe("Alias2");
      const aliases = sourceFile.statements.filter(ts.isTypeAliasDeclaration);
      expect(aliases.map((alias) => alias.name.text)).toEqual(["Alias", "Alias2"]);
      expect(aliases[1]?.type.getText()).toBe("Alias");
    });

    it("candidate: alias chain resolves to non_generic_alias origin, not direct", () => {
      const actual = actualWideningSummary(selectedExpression, { checker: fixture.checker, program: fixture.program });
      expectWideningSummary(actual, {
        kind: "candidate",
        summary: {
          expressionText: "source",
          source: "variable_initializer",
          origin: "non_generic_alias",
        },
      });
    });
  });
});

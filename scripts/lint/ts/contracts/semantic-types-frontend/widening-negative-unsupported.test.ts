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

// 9 independent single-case fixtures; each has a distinct unsupported-target source, not a shared inventory.
allowWideningFixtureCallCount(12, "9 independent unsupported no-candidate fixtures, not a shared inventory");

afterEach(cleanupWideningFixtureTempDirs);

/**
 * Unsupported no-candidate resolver matrix. Future support no-candidate rows live in
 * `widening-negative.test.ts` to stay under the
 * scripts line-count limit.
 *
 * Each row has a fixture invariant test and an ordinary rejection regression.
 * Expected reasons are assertion data only; they are never fed into the resolver.
 */
describe("unsupported no-candidate matrix", () => {
  describe("direct type parameter target T", () => {
    const source = `
      declare function accept<T>(value: T): void;
      declare const source: string;
      function forward<T>(input: T): void {
        accept(input);
      }
      forward(source);
    `;
    const fixture = wideningFixtureProgram(source);
    const selectedExpression = expressionByText(fixture.sourceFile, "input");

    it("fixture invariant: forwarded argument targets an unconstrained type parameter", () => {
      const { sourceFile } = fixture;
      const expression = expressionByText(sourceFile, "input");
      const call = expression.parent;
      if (!ts.isCallExpression(call)) throw new Error("expected a call expression");
      expect(call.expression.getText()).toBe("accept");
      const forward = sourceFile.statements.find(
        (statement): statement is ts.FunctionDeclaration =>
          ts.isFunctionDeclaration(statement) && statement.name?.text === "forward",
      );
      if (forward?.typeParameters?.length !== 1) throw new Error("expected a generic forwarding function");
      expect(forward.typeParameters[0]?.constraint).toBeUndefined();
    });

    it("rejected: direct type parameter target is unsupported, not a candidate", () => {
      const actual = actualWideningSummary(selectedExpression, { checker: fixture.checker, program: fixture.program });
      expectWideningSummary(actual, {
        kind: "rejected",
        summary: {
          expressionText: "input",
          source: "call_argument",
          reason: "generic_type_parameter",
        },
      });
    });
  });

  describe("generic array target T[]", () => {
    const source = `
      declare function accept<T>(values: T[]): void;
      declare const source: string;
      function forward<T>(input: T): void {
        accept([input]);
      }
      forward(source);
    `;
    const fixture = wideningFixtureProgram(source);
    const selectedExpression = expressionByText(fixture.sourceFile, "input");

    it("fixture invariant: forwarded argument is an element of a generic array target", () => {
      const { sourceFile } = fixture;
      const expression = expressionByText(sourceFile, "input");
      const array = expression.parent;
      if (!ts.isArrayLiteralExpression(array)) throw new Error("expected an array literal");
      const call = array.parent;
      if (!ts.isCallExpression(call)) throw new Error("expected array passed to a call");
      const accept = sourceFile.statements.find(
        (statement): statement is ts.FunctionDeclaration =>
          ts.isFunctionDeclaration(statement) && statement.name?.text === "accept",
      );
      const parameterType = accept?.parameters[0]?.type;
      if (!parameterType || !ts.isArrayTypeNode(parameterType)) throw new Error("expected T[] parameter");
    });

    it("rejected: generic array target is unsupported, not a candidate", () => {
      const actual = actualWideningSummary(selectedExpression, { checker: fixture.checker, program: fixture.program });
      expectWideningSummary(actual, {
        kind: "rejected",
        summary: {
          expressionText: "input",
          source: "call_argument",
          reason: "generic_array_target",
        },
      });
    });
  });

  describe("generic readonly array target ReadonlyArray<T>", () => {
    const source = `
      declare function accept<T>(values: ReadonlyArray<T>): void;
      declare const source: string;
      function forward<T>(input: T): void {
        accept([input]);
      }
      forward(source);
    `;
    const fixture = wideningFixtureProgram(source);
    const selectedExpression = expressionByText(fixture.sourceFile, "input");

    it("fixture invariant: forwarded argument is an element of a generic readonly array target", () => {
      const { sourceFile } = fixture;
      const expression = expressionByText(sourceFile, "input");
      const array = expression.parent;
      if (!ts.isArrayLiteralExpression(array)) throw new Error("expected an array literal");
      const accept = sourceFile.statements.find(
        (statement): statement is ts.FunctionDeclaration =>
          ts.isFunctionDeclaration(statement) && statement.name?.text === "accept",
      );
      const parameterType = accept?.parameters[0]?.type;
      if (!parameterType || !ts.isTypeReferenceNode(parameterType))
        throw new Error("expected readonly array reference");
      expect(parameterType.typeName.getText()).toBe("ReadonlyArray");
    });

    it("rejected: generic readonly array target is unsupported, not a candidate", () => {
      const actual = actualWideningSummary(selectedExpression, { checker: fixture.checker, program: fixture.program });
      expectWideningSummary(actual, {
        kind: "rejected",
        summary: {
          expressionText: "input",
          source: "call_argument",
          reason: "generic_readonly_array_target",
        },
      });
    });
  });

  describe("generic object property target { role: T }", () => {
    const source = `
      declare function accept<T>(options: { role: T }): void;
      declare const source: string;
      function forward<T>(input: T): void {
        accept({ role: input });
      }
      forward(source);
    `;
    const fixture = wideningFixtureProgram(source);
    const selectedExpression = expressionByText(fixture.sourceFile, "input");

    it("fixture invariant: forwarded argument is a property of a generic object target", () => {
      const { sourceFile } = fixture;
      const expression = expressionByText(sourceFile, "input");
      const property = expression.parent;
      if (!ts.isPropertyAssignment(property)) throw new Error("expected a property assignment");
      const accept = sourceFile.statements.find(
        (statement): statement is ts.FunctionDeclaration =>
          ts.isFunctionDeclaration(statement) && statement.name?.text === "accept",
      );
      const parameterType = accept?.parameters[0]?.type;
      if (!parameterType || !ts.isTypeLiteralNode(parameterType)) throw new Error("expected object parameter type");
      expect(parameterType.members[0]?.getText()).toBe("role: T");
    });

    it("rejected: generic object property target is unsupported, not a candidate", () => {
      const actual = actualWideningSummary(selectedExpression, { checker: fixture.checker, program: fixture.program });
      expectWideningSummary(actual, {
        kind: "rejected",
        summary: {
          expressionText: "input",
          source: "object_property",
          reason: "generic_object_property",
        },
      });
    });
  });

  describe("type parameter constraint-derived concrete-looking target", () => {
    const source = `
      declare function accept<T extends string>(value: T): void;
      declare const source: string;
      function forward<T extends string>(input: T): void {
        accept(input);
      }
      forward(source);
    `;
    const fixture = wideningFixtureProgram(source);
    const selectedExpression = expressionByText(fixture.sourceFile, "input");

    it("fixture invariant: forwarded argument targets a type parameter constrained to string", () => {
      const { sourceFile } = fixture;
      const expression = expressionByText(sourceFile, "input");
      const call = expression.parent;
      if (!ts.isCallExpression(call)) throw new Error("expected a call expression");
      const forward = sourceFile.statements.find(
        (statement): statement is ts.FunctionDeclaration =>
          ts.isFunctionDeclaration(statement) && statement.name?.text === "forward",
      );
      const typeParameter = forward?.typeParameters?.[0];
      if (!typeParameter?.constraint) throw new Error("expected a constrained type parameter");
      expect(typeParameter.constraint.getText()).toBe("string");
    });

    it("rejected: constraint-derived concrete-looking target is unsupported, not a candidate", () => {
      const actual = actualWideningSummary(selectedExpression, { checker: fixture.checker, program: fixture.program });
      expectWideningSummary(actual, {
        kind: "rejected",
        summary: {
          expressionText: "input",
          source: "call_argument",
          reason: "constraint_derived_target",
        },
      });
    });
  });

  describe("generic callback return () => T", () => {
    const source = `
      declare function accept<T>(callback: () => T): void;
      declare const source: string;
      function forward<T>(input: T): void {
        accept(() => input);
      }
      forward(source);
    `;
    const fixture = wideningFixtureProgram(source);
    const selectedExpression = expressionByText(fixture.sourceFile, "input");

    it("fixture invariant: callback return type is an unconstrained type parameter", () => {
      const { sourceFile } = fixture;
      const expression = expressionByText(sourceFile, "input");
      const arrow = expression.parent;
      if (!ts.isArrowFunction(arrow)) throw new Error("expected an arrow callback");
      const accept = sourceFile.statements.find(
        (statement): statement is ts.FunctionDeclaration =>
          ts.isFunctionDeclaration(statement) && statement.name?.text === "accept",
      );
      const callbackType = accept?.parameters[0]?.type;
      if (!callbackType || !ts.isFunctionTypeNode(callbackType)) throw new Error("expected a function type parameter");
      expect(callbackType.type.getText()).toBe("T");
    });

    it("rejected: generic callback return is unsupported, not a candidate", () => {
      const actual = actualWideningSummary(selectedExpression, { checker: fixture.checker, program: fixture.program });
      expectWideningSummary(actual, {
        kind: "rejected",
        summary: {
          expressionText: "input",
          source: "callback_return",
          reason: "generic_callback_return",
        },
      });
    });
  });

  describe("namespace/member JSX component selector", () => {
    const source = `
      declare const source: string;
      declare namespace Namespace {
        function Component(props: { role: string }): null;
      }
      const element = <Namespace.Component role={source} />;
    `;
    const fixture = wideningFixtureProgram(source);
    const selectedExpression = expressionByText(fixture.sourceFile, "source");

    it("fixture invariant: JSX component tag is a namespace/member selector, not a plain identifier", () => {
      const { sourceFile } = fixture;
      const expression = expressionByText(sourceFile, "source");
      if (!ts.isJsxExpression(expression.parent)) throw new Error("expected a JSX expression container");
      const attribute = expression.parent.parent;
      if (!ts.isJsxAttribute(attribute)) throw new Error("expected a JSX attribute");
      const element = attribute.parent.parent;
      if (!ts.isJsxSelfClosingElement(element)) throw new Error("expected a self-closing JSX element");
      expect(ts.isPropertyAccessExpression(element.tagName)).toBe(true);
      expect(element.tagName.getText()).toBe("Namespace.Component");
    });

    it("rejected: namespace/member JSX component selector is unsupported, not a candidate", () => {
      const actual = actualWideningSummary(selectedExpression, { checker: fixture.checker, program: fixture.program });
      expectWideningSummary(actual, {
        kind: "rejected",
        summary: {
          expressionText: "source",
          source: "jsx_prop",
          reason: "namespace_or_member_jsx",
        },
      });
    });
  });

  describe("dynamic computed key", () => {
    const source = `
      declare const source: string;
      declare const key: string;
      declare function accept(options: Record<string, string>): void;
      accept({ [key]: source });
    `;
    const fixture = wideningFixtureProgram(source);
    const selectedExpression = expressionByText(fixture.sourceFile, "source");

    it("fixture invariant: object property has a dynamic computed key", () => {
      const { sourceFile } = fixture;
      const expression = expressionByText(sourceFile, "source");
      const property = expression.parent;
      if (!ts.isPropertyAssignment(property)) throw new Error("expected a property assignment");
      if (!ts.isComputedPropertyName(property.name)) throw new Error("expected a computed property name");
      expect(property.name.expression.getText()).toBe("key");
    });

    it("rejected: dynamic computed key is unsupported, not a candidate", () => {
      const actual = actualWideningSummary(selectedExpression, { checker: fixture.checker, program: fixture.program });
      expectWideningSummary(actual, {
        kind: "rejected",
        summary: {
          expressionText: "source",
          source: "object_property",
          reason: "dynamic_key",
        },
      });
    });
  });

  describe("interprocedural object flow", () => {
    const source = `
      declare const source: string;
      function build(): { role: string } {
        const options = { role: source };
        return options;
      }
      declare function accept(options: { role: string }): void;
      accept(build());
    `;
    const fixture = wideningFixtureProgram(source);
    const selectedExpression = expressionByText(fixture.sourceFile, "source");

    it("fixture invariant: leaf assignment flows into the target through an intermediate function return", () => {
      const { sourceFile } = fixture;
      const expression = expressionByText(sourceFile, "source");
      const property = expression.parent;
      if (!ts.isPropertyAssignment(property)) throw new Error("expected a property assignment");
      const objectLiteral = property.parent;
      if (!ts.isObjectLiteralExpression(objectLiteral)) throw new Error("expected an object literal");
      const declaration = objectLiteral.parent;
      if (!ts.isVariableDeclaration(declaration)) throw new Error("expected intermediate variable construction");
      const build = declaration.parent.parent.parent.parent;
      if (!ts.isFunctionDeclaration(build)) throw new Error("expected interprocedural function owner");
      expect(build.name?.text).toBe("build");
    });

    it("rejected: interprocedural object flow is unsupported, not a candidate", () => {
      const actual = actualWideningSummary(selectedExpression, { checker: fixture.checker, program: fixture.program });
      expectWideningSummary(actual, {
        kind: "rejected",
        summary: {
          expressionText: "source",
          source: "object_property",
          reason: "interprocedural_flow",
        },
      });
    });
  });
});

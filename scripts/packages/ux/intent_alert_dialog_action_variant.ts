import ts from "@typescript/typescript6";
import type { Issue } from "../../lib/lint-runner";

const INTENT_ALERT_DIALOG_MODULE = "@/components/ui/intent-alert-dialog";
const INTENT_ACTION_VARIANTS = new Set(["default", "destructive", "outline", "secondary", "ghost", "link"]);
const INTENT_DESTRUCTIVE_WORDS = [
  "discard",
  "reset",
  "delete",
  "clear",
  "remove",
  "revoke",
  "deactivate",
  "destroy",
  "releaseall",
];

const issueAt = (rootDir: string, filePath: string, source: ts.SourceFile, node: ts.Node, message: string): Issue => {
  const { line, character } = source.getLineAndCharacterOfPosition(node.getStart(source));
  return {
    file: pathRelative(rootDir, filePath),
    line: line + 1,
    column: character + 1,
    message,
  };
};

const pathRelative = (rootDir: string, filePath: string): string => {
  const relative = filePath.startsWith(`${rootDir}/`) ? filePath.slice(rootDir.length + 1) : filePath;
  return relative.replaceAll("\\", "/");
};

const importedIntentAlertDialogNames = (source: ts.SourceFile): Set<string> => {
  const names = new Set<string>();
  for (const statement of source.statements) {
    if (
      !ts.isImportDeclaration(statement) ||
      !ts.isStringLiteral(statement.moduleSpecifier) ||
      statement.moduleSpecifier.text !== INTENT_ALERT_DIALOG_MODULE
    ) {
      continue;
    }
    const bindings = statement.importClause?.namedBindings;
    if (bindings && ts.isNamedImports(bindings)) {
      for (const element of bindings.elements) {
        if ((element.propertyName ?? element.name).text === "IntentAlertDialog") names.add(element.name.text);
      }
    }
  }
  return names;
};

const unwrapExpression = (expression: ts.Expression): ts.Expression => {
  if (
    ts.isParenthesizedExpression(expression) ||
    ts.isAsExpression(expression) ||
    ts.isTypeAssertionExpression(expression) ||
    ts.isSatisfiesExpression(expression)
  ) {
    return unwrapExpression(expression.expression);
  }
  return expression;
};

const expressionBranches = (expression: ts.Expression): ts.Expression[] => {
  const unwrapped = unwrapExpression(expression);
  if (ts.isConditionalExpression(unwrapped)) {
    return [...expressionBranches(unwrapped.whenTrue), ...expressionBranches(unwrapped.whenFalse)];
  }
  return [unwrapped];
};

const objectProperty = (object: ts.ObjectLiteralExpression, name: string): ts.Expression | undefined => {
  const property = object.properties.find((candidate) => {
    if (!ts.isPropertyAssignment(candidate)) return false;
    const propertyName = candidate.name;
    return (ts.isIdentifier(propertyName) || ts.isStringLiteral(propertyName)) && propertyName.text === name;
  });
  return property && ts.isPropertyAssignment(property) ? property.initializer : undefined;
};

const actionObjects = (expression: ts.Expression): ts.ObjectLiteralExpression[] =>
  expressionBranches(expression).flatMap((branch) => {
    const unwrapped = unwrapExpression(branch);
    return ts.isObjectLiteralExpression(unwrapped) ? [unwrapped] : [];
  });

const staticStringBranches = (expression: ts.Expression): string[] | undefined => {
  const values: string[] = [];
  for (const branch of expressionBranches(expression)) {
    if (ts.isStringLiteral(branch) || ts.isNoSubstitutionTemplateLiteral(branch)) {
      values.push(branch.text);
      continue;
    }
    return undefined;
  }
  return values;
};

const actionSignalBranches = (expression: ts.Expression): boolean[] =>
  expressionBranches(expression).map((branch) => {
    const text = branch.getText().toLowerCase();
    return INTENT_DESTRUCTIVE_WORDS.some((word) => text.includes(word)) && !text.includes("recommended");
  });

const actionHasDestructiveSignal = (object: ts.ObjectLiteralExpression): boolean => {
  const label = objectProperty(object, "label");
  const onClick = objectProperty(object, "onClick");
  if (label?.getText().toLowerCase().includes("recommended")) return false;
  return [label, onClick]
    .filter((expression): expression is ts.Expression => expression !== undefined)
    .some((expression) => {
      const branches = actionSignalBranches(expression);
      return branches.length > 0 && branches.every(Boolean);
    });
};

const actionObjectExpression = (actions: ts.Expression | undefined, name: string): ts.Expression | undefined => {
  if (!actions) return undefined;
  const actionRoot = unwrapExpression(actions);
  return ts.isObjectLiteralExpression(actionRoot) ? objectProperty(actionRoot, name) : undefined;
};

const jsxElementAttributes = (element: ts.JsxElement | ts.JsxSelfClosingElement): ts.JsxAttributes =>
  ts.isJsxElement(element) ? element.openingElement.attributes : element.attributes;

const jsxExpressionAttribute = (
  element: ts.JsxElement | ts.JsxSelfClosingElement,
  name: string,
): ts.Expression | undefined => {
  const attribute = jsxElementAttributes(element).properties.find(
    (property): property is ts.JsxAttribute =>
      ts.isJsxAttribute(property) && ts.isIdentifier(property.name) && property.name.text === name,
  );
  return attribute?.initializer && ts.isJsxExpression(attribute.initializer)
    ? attribute.initializer.expression
    : undefined;
};

const actionVariantValues = (object: ts.ObjectLiteralExpression): string[] | undefined => {
  const expression = objectProperty(object, "variant");
  return expression ? staticStringBranches(expression) : undefined;
};

const checkIntentActionVariants = (
  rootDir: string,
  filePath: string,
  source: ts.SourceFile,
  name: "primary" | "secondary",
  objects: ts.ObjectLiteralExpression[],
): Issue[] =>
  objects.flatMap((object) => {
    const variants = actionVariantValues(object);
    if (variants?.every((variant) => INTENT_ACTION_VARIANTS.has(variant))) return [];
    return [
      issueAt(
        rootDir,
        filePath,
        source,
        object,
        `IntentAlertDialog ${name} action must declare a Button variant from the closed vocabulary.`,
      ),
    ];
  });

const checkDestructiveIntent = (
  rootDir: string,
  filePath: string,
  source: ts.SourceFile,
  content: ts.Expression | undefined,
  primaryObjects: ts.ObjectLiteralExpression[],
): Issue[] => {
  const contentRoot = content ? unwrapExpression(content) : undefined;
  const intentExpression =
    contentRoot && ts.isObjectLiteralExpression(contentRoot) ? objectProperty(contentRoot, "intent") : undefined;
  const intent = intentExpression ? unwrapExpression(intentExpression) : undefined;
  if (
    !intent ||
    (!ts.isStringLiteral(intent) && !ts.isNoSubstitutionTemplateLiteral(intent)) ||
    intent.text !== "destructive"
  ) {
    return [];
  }

  return primaryObjects.flatMap((object) => {
    const variants = actionVariantValues(object);
    if (!variants || variants.every((variant) => variant === "destructive")) return [];
    return [
      issueAt(
        rootDir,
        filePath,
        source,
        object,
        'IntentAlertDialog content intent="destructive" requires primary variant="destructive".',
      ),
    ];
  });
};

const checkDestructiveIntentSignals = (
  rootDir: string,
  filePath: string,
  source: ts.SourceFile,
  primaryObjects: ts.ObjectLiteralExpression[],
): Issue[] =>
  primaryObjects.flatMap((object) => {
    const variants = actionVariantValues(object);
    if (!variants || !actionHasDestructiveSignal(object) || variants.every((variant) => variant === "destructive")) {
      return [];
    }
    return [
      issueAt(rootDir, filePath, source, object, 'Destructive confirmation actions must use variant="destructive".'),
    ];
  });

export const checkIntentAlertDialogActions = (
  rootDir: string,
  filePath: string,
  source: ts.SourceFile,
  element: ts.JsxElement | ts.JsxSelfClosingElement,
): Issue[] => {
  const tagName = ts.isJsxElement(element) ? element.openingElement.tagName : element.tagName;
  if (!ts.isIdentifier(tagName) || !importedIntentAlertDialogNames(source).has(tagName.text)) return [];

  const actionsExpression = jsxExpressionAttribute(element, "actions");
  if (!actionsExpression) return [];
  const primaryExpression = actionObjectExpression(actionsExpression, "primary");
  const primaryObjects = primaryExpression ? actionObjects(primaryExpression) : [];
  const secondaryExpression = actionObjectExpression(actionsExpression, "secondary");
  const secondaryObjects = secondaryExpression ? actionObjects(secondaryExpression) : [];
  return [
    ...checkIntentActionVariants(rootDir, filePath, source, "primary", primaryObjects),
    ...checkIntentActionVariants(rootDir, filePath, source, "secondary", secondaryObjects),
    ...checkDestructiveIntent(rootDir, filePath, source, jsxExpressionAttribute(element, "content"), primaryObjects),
    ...checkDestructiveIntentSignals(rootDir, filePath, source, primaryObjects),
  ];
};

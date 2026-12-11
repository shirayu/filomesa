import path from "node:path";
import type { TSESTree } from "@typescript-eslint/typescript-estree";
import {
  DYNAMIC_EXPRESSION_PREFIX,
  type InterpolationOptions,
  type PropertyKeyUsage,
  type TranslationUsage,
} from "./ast-types.js";

const isTraversableNode = (value: unknown): value is TSESTree.Node =>
  value !== null && typeof value === "object" && "type" in value;

export function traverseAST(
  node: TSESTree.Node,
  usages: TranslationUsage[],
  propertyKeyValues: Map<string, PropertyKeyUsage[]>,
  filePath: string,
  sourceText: string,
): void {
  if (node.type === "CallExpression") {
    handleCallExpression(node, usages, filePath, sourceText);
  }

  if (node.type === "Property") {
    handlePropertyNode(node, propertyKeyValues, filePath);
  }

  if (node.type === "JSXAttribute") {
    handleJSXAttribute(node, usages, propertyKeyValues, filePath);
  }

  for (const child of Object.values(node)) {
    if (Array.isArray(child)) {
      child.forEach((item) => {
        if (isTraversableNode(item)) {
          traverseAST(item, usages, propertyKeyValues, filePath, sourceText);
        }
      });
    } else if (isTraversableNode(child)) {
      traverseAST(child, usages, propertyKeyValues, filePath, sourceText);
    }
  }
}

export function extractKeysFromContentRegex(content: string, filePath: string): TranslationUsage[] {
  const usages: TranslationUsage[] = [];
  const lines = content.split("\n");

  for (let lineIndex = 0; lineIndex < lines.length; lineIndex++) {
    const line = lines[lineIndex];
    // regex: justified - parses repository source for repository analysis or contract tooling
    const tCallRegex = /\bt\s*\(\s*['"`]([^'"`]+)['"`]\s*\)/g;
    let match: RegExpExecArray | null;

    tCallRegex.lastIndex = 0;
    match = tCallRegex.exec(line);
    while (match !== null) {
      usages.push({
        key: match[1],
        file: path.relative(process.cwd(), filePath),
        line: lineIndex + 1,
        column: match.index + 1,
      });
      match = tCallRegex.exec(line);
    }
  }

  return usages;
}

function handleCallExpression(
  node: TSESTree.CallExpression,
  usages: TranslationUsage[],
  filePath: string,
  sourceText: string,
): void {
  if (!isTranslationCall(node)) {
    return;
  }

  const firstArg = node.arguments[0];
  if (!firstArg) {
    return;
  }

  const normalizedArg = firstArg.type === "SpreadElement" ? firstArg.argument : firstArg;
  const location = node.loc!;

  addTranslationUsage(normalizedArg, node.arguments[1], location, filePath, sourceText, usages);
}

function isTranslationCall(node: TSESTree.CallExpression): boolean {
  if (node.callee.type === "Identifier" && node.callee.name === "t") {
    return true;
  }

  // Matches the `tRef.current("key")` convention used to keep a stable `t`
  // reference across renders (e.g. inside effects that must not re-run when
  // the translation function identity changes).
  return (
    node.callee.type === "MemberExpression" &&
    !node.callee.computed &&
    node.callee.object.type === "Identifier" &&
    node.callee.object.name === "tRef" &&
    node.callee.property.type === "Identifier" &&
    node.callee.property.name === "current"
  );
}

function addTranslationUsage(
  arg: TSESTree.Node,
  optionsArg: TSESTree.CallExpressionArgument | undefined,
  location: TSESTree.SourceLocation,
  filePath: string,
  sourceText: string,
  usages: TranslationUsage[],
): void {
  const baseUsage = {
    file: path.relative(process.cwd(), filePath),
    line: location.start.line,
    column: location.start.column + 1,
  };

  if (arg.type === "Literal" && typeof arg.value === "string") {
    usages.push({ ...baseUsage, key: arg.value, interpolation: extractInterpolationOptions(optionsArg) });
    return;
  }

  if (arg.type === "TemplateLiteral") {
    const templateValue = reconstructTemplateValue(arg);
    const isDynamic = templateValue.includes("${");
    usages.push({
      ...baseUsage,
      key: templateValue,
      isDynamic,
      ...(isDynamic ? {} : { interpolation: extractInterpolationOptions(optionsArg) }),
    });
    return;
  }

  const expressionSummary = describeExpression(arg, sourceText);
  usages.push({
    ...baseUsage,
    key: `${DYNAMIC_EXPRESSION_PREFIX}${expressionSummary}`,
    isDynamic: true,
  });
}

function extractInterpolationOptions(optionsArg: TSESTree.CallExpressionArgument | undefined): InterpolationOptions {
  if (!optionsArg) {
    return { providedKeys: [], isStatic: true };
  }

  if (optionsArg.type !== "ObjectExpression") {
    return { providedKeys: [], isStatic: false };
  }

  const providedKeys: string[] = [];
  let isStatic = true;

  for (const property of optionsArg.properties) {
    if (property.type === "SpreadElement") {
      isStatic = false;
      continue;
    }

    if (property.computed || (property.key.type !== "Identifier" && property.key.type !== "Literal")) {
      isStatic = false;
      continue;
    }

    const key = property.key.type === "Identifier" ? property.key.name : property.key.value;
    if (typeof key === "string") {
      providedKeys.push(key);
    }
  }

  return { providedKeys, isStatic };
}

function handlePropertyNode(
  node: TSESTree.Property,
  propertyKeyValues: Map<string, PropertyKeyUsage[]>,
  filePath: string,
): void {
  if (node.key.type !== "Identifier" && node.key.type !== "Literal") {
    return;
  }

  const propertyName = node.key.type === "Identifier" ? node.key.name : String(node.key.value);
  if (propertyName === "fieldKey") {
    return;
  }
  if (!propertyName.endsWith("Key")) {
    return;
  }

  if (
    node.value.type === "Literal" &&
    typeof node.value.value === "string" &&
    isLikelyTranslationKeyLiteral(node.value.value)
  ) {
    const location = node.loc!;
    const usage: PropertyKeyUsage = {
      key: node.value.value,
      file: path.relative(process.cwd(), filePath),
      line: location.start.line,
      column: location.start.column + 1,
    };
    const existing = propertyKeyValues.get(propertyName) ?? [];
    propertyKeyValues.set(propertyName, [...existing, usage]);
  }
}

function handleJSXAttribute(
  node: TSESTree.JSXAttribute,
  usages: TranslationUsage[],
  propertyKeyValues: Map<string, PropertyKeyUsage[]>,
  filePath: string,
): void {
  const i18nAttributes = new Set(["placeholder", "label", "title", "aria-label", "alt"]);
  const attrName = node.name.type === "JSXIdentifier" ? node.name.name : null;
  if (!attrName) {
    return;
  }

  if (
    attrName !== "fieldKey" &&
    attrName.endsWith("Key") &&
    node.value?.type === "Literal" &&
    typeof node.value.value === "string" &&
    isLikelyTranslationKeyLiteral(node.value.value)
  ) {
    const existing = propertyKeyValues.get(attrName) ?? [];
    propertyKeyValues.set(attrName, [
      ...existing,
      {
        key: node.value.value,
        file: path.relative(process.cwd(), filePath),
        line: node.loc?.start.line ?? 1,
        column: (node.loc?.start.column ?? 0) + 1,
      },
    ]);
  }

  if (!i18nAttributes.has(attrName)) {
    return;
  }

  if (node.value?.type === "Literal" && typeof node.value.value === "string") {
    const stringValue = node.value.value;

    if (isTrivialString(stringValue)) {
      return;
    }

    const location = node.loc!;
    usages.push({
      key: `__LITERAL__:${stringValue}`,
      file: path.relative(process.cwd(), filePath),
      line: location.start.line,
      column: location.start.column + 1,
    });
  }
}

function isLikelyTranslationKeyLiteral(value: string): boolean {
  // regex: justified - parses repository source for repository analysis or contract tooling
  if (value.trim() !== value || /\s/.test(value)) {
    return false;
  }

  return value.includes(".");
}

function isTrivialString(str: string): boolean {
  if (str.length === 0 || str.length === 1) {
    return true;
  }

  // regex: justified - parses repository source for repository analysis or contract tooling
  if (/^\d+$/.test(str)) {
    return true;
  }

  // regex: justified - parses repository source for repository analysis or contract tooling
  if (/^[^\w\s]+$/.test(str)) {
    return true;
  }

  const technicalIds = new Set(["id", "key", "value", "name", "type", "role", "src", "href", "alt"]);
  if (technicalIds.has(str.toLowerCase())) {
    return true;
  }

  return false;
}

function reconstructTemplateValue(template: TSESTree.TemplateLiteral): string {
  let result = "";

  for (let i = 0; i < template.quasis.length; i++) {
    result += template.quasis[i].value.raw;

    if (i < template.expressions.length) {
      const expr = template.expressions[i];
      if (expr.type === "Identifier") {
        result += `\${${expr.name}}`;
      } else {
        // biome-ignore lint/suspicious/noTemplateCurlyInString: intentional string literal for template reconstruction
        result += "${expression}";
      }
    }
  }

  return result;
}

function describeExpression(expression: TSESTree.Node, sourceText: string, depth = 0): string {
  if (depth > 3) {
    return expression.type;
  }

  switch (expression.type) {
    case "Identifier":
      return expression.name;
    case "Literal":
      return typeof expression.value === "string" ? `"${expression.value}"` : String(expression.value);
    case "MemberExpression": {
      const objectText = describeExpression(expression.object, sourceText, depth + 1);
      const propertyText =
        expression.property.type === "Identifier"
          ? expression.property.name
          : describeExpression(expression.property, sourceText, depth + 1);
      return expression.computed ? `${objectText}[${propertyText}]` : `${objectText}.${propertyText}`;
    }
    case "CallExpression":
      return `${describeExpression(expression.callee, sourceText, depth + 1)}(...)`;
    case "ThisExpression":
      return "this";
    case "TemplateLiteral":
      return reconstructTemplateValue(expression);
    case "SpreadElement":
      return `...${describeExpression(expression.argument, sourceText, depth + 1)}`;
    default: {
      if (expression.range && Array.isArray(expression.range)) {
        const [start, end] = expression.range;
        const snippet = sourceText.slice(start, end);
        return snippet.length > 80 ? `${snippet.slice(0, 77)}...` : snippet;
      }
      return expression.type;
    }
  }
}

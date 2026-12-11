import fs from "node:fs";
import path from "node:path";
import ts from "@typescript/typescript6";

export type GeneratedContractValueSet = {
  readonly typeName: string;
  readonly objectName: string;
  readonly values: ReadonlySet<string>;
  readonly targetsByValue: ReadonlyMap<string, string>;
};

export type GeneratedContractIndex = {
  readonly closedTypeNames: ReadonlySet<string>;
  readonly valueSets: readonly GeneratedContractValueSet[];
  readonly valuesByObjectName: ReadonlyMap<string, GeneratedContractValueSet>;
};

type ConstObjectContract = {
  readonly objectName: string;
  readonly values: ReadonlySet<string>;
  readonly targetsByValue: ReadonlyMap<string, string>;
};

const propertyNameText = (name: ts.PropertyName): string | null => {
  if (ts.isIdentifier(name) || ts.isStringLiteral(name) || ts.isNumericLiteral(name)) return name.text;
  return null;
};

const unwrapConstObjectExpression = (expression: ts.Expression): ts.Expression => {
  if (
    ts.isSatisfiesExpression(expression) ||
    ts.isAsExpression(expression) ||
    ts.isParenthesizedExpression(expression)
  ) {
    return unwrapConstObjectExpression(expression.expression);
  }
  return expression;
};

const unwrapTypeNode = (node: ts.TypeNode): ts.TypeNode => {
  if (ts.isParenthesizedTypeNode(node)) return unwrapTypeNode(node.type);
  return node;
};

const generatedContractPaths = (rootDir: string): string[] => [
  path.join(rootDir, "frontend", "src", "types", "api", "contracts.gen.ts"),
  path.join(rootDir, "frontend", "src", "types", "workflow", "contracts.gen.ts"),
];

const constObjectContractFromDeclaration = (declaration: ts.VariableDeclaration): ConstObjectContract | null => {
  if (!ts.isIdentifier(declaration.name) || !declaration.initializer) return null;
  const expression = unwrapConstObjectExpression(declaration.initializer);
  if (!ts.isObjectLiteralExpression(expression)) return null;
  const values = new Set<string>();
  const targetsByValue = new Map<string, string>();
  for (const property of expression.properties) {
    if (!ts.isPropertyAssignment(property) || !ts.isStringLiteral(property.initializer)) continue;
    const propertyName = propertyNameText(property.name);
    if (propertyName === null) continue;
    values.add(property.initializer.text);
    targetsByValue.set(property.initializer.text, `${declaration.name.text}.${propertyName}`);
  }
  if (values.size === 0) return null;
  return {
    objectName: declaration.name.text,
    values,
    targetsByValue,
  };
};

const exportedConstObjects = (source: ts.SourceFile): Map<string, ConstObjectContract> => {
  const contracts = new Map<string, ConstObjectContract>();
  for (const statement of source.statements) {
    if (!ts.isVariableStatement(statement)) continue;
    const declaration = statement.declarationList.declarations[0];
    if (!declaration) continue;
    const contract = constObjectContractFromDeclaration(declaration);
    if (contract) contracts.set(contract.objectName, contract);
  }
  return contracts;
};

const constObjectNameFromDerivedType = (node: ts.TypeNode): string | null => {
  if (!ts.isIndexedAccessTypeNode(node)) return null;
  const objectType = unwrapTypeNode(node.objectType);
  if (!ts.isTypeQueryNode(objectType)) return null;
  const expressionName = objectType.exprName;
  return ts.isIdentifier(expressionName) ? expressionName.text : null;
};

const typeReferenceName = (node: ts.TypeNode): string | null =>
  ts.isTypeReferenceNode(node) && ts.isIdentifier(node.typeName) ? node.typeName.text : null;

const contractSourceFile = (contractPath: string): ts.SourceFile =>
  ts.createSourceFile(contractPath, fs.readFileSync(contractPath, "utf8"), ts.ScriptTarget.Latest, true);

const addDerivedTypeAlias = (
  alias: ts.TypeAliasDeclaration,
  constObjects: ReadonlyMap<string, ConstObjectContract>,
  valueSets: GeneratedContractValueSet[],
  valuesByObjectName: Map<string, GeneratedContractValueSet>,
): boolean => {
  const objectName = constObjectNameFromDerivedType(alias.type);
  if (objectName === null) return false;
  const objectContract = constObjects.get(objectName);
  if (!objectContract) return true;
  const valueSet: GeneratedContractValueSet = {
    typeName: alias.name.text,
    objectName: objectContract.objectName,
    values: objectContract.values,
    targetsByValue: objectContract.targetsByValue,
  };
  valueSets.push(valueSet);
  valuesByObjectName.set(objectContract.objectName, valueSet);
  return true;
};

const addUnionTypeAlias = (alias: ts.TypeAliasDeclaration, valueSets: GeneratedContractValueSet[]): void => {
  if (!ts.isUnionTypeNode(alias.type)) return;
  const referencedSets = alias.type.types
    .map(typeReferenceName)
    .map((typeName) => valueSets.find((valueSet) => valueSet.typeName === typeName))
    .filter((valueSet): valueSet is GeneratedContractValueSet => valueSet !== undefined);
  if (referencedSets.length !== alias.type.types.length || referencedSets.length === 0) return;
  const values = new Set<string>();
  const targetsByValue = new Map<string, string>();
  for (const referencedSet of referencedSets) {
    for (const value of referencedSet.values) values.add(value);
    for (const [value, target] of referencedSet.targetsByValue) targetsByValue.set(value, target);
  }
  valueSets.push({
    typeName: alias.name.text,
    objectName: alias.name.text,
    values,
    targetsByValue,
  });
};

export const readGeneratedContractIndex = (rootDir: string): GeneratedContractIndex => {
  const valueSets: GeneratedContractValueSet[] = [];
  const valuesByObjectName = new Map<string, GeneratedContractValueSet>();
  const closedTypeNames = new Set<string>();
  const pendingUnionAliases: ts.TypeAliasDeclaration[] = [];

  for (const contractPath of generatedContractPaths(rootDir)) {
    if (!fs.existsSync(contractPath)) continue;
    const source = contractSourceFile(contractPath);
    const constObjects = exportedConstObjects(source);
    for (const statement of source.statements) {
      if (!ts.isTypeAliasDeclaration(statement)) continue;
      closedTypeNames.add(statement.name.text);
      if (!addDerivedTypeAlias(statement, constObjects, valueSets, valuesByObjectName))
        pendingUnionAliases.push(statement);
    }
  }

  for (const alias of pendingUnionAliases) {
    addUnionTypeAlias(alias, valueSets);
  }

  return { closedTypeNames, valueSets, valuesByObjectName };
};

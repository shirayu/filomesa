import fs from "node:fs";
import ts from "@typescript/typescript6";
import type { Issue } from "../../../../lib/lint-runner";
import { isCli, runCli } from "../../../../lib/lint-runner";

const DEFAULT_ARTIFACT_PATH = "scripts/lint/ts/contracts/closed-contract-widening/required-scenarios.gen.ts";
const REQUIRED_INTERFACE_NAME = "RequiredAuditScenario";
const REQUIRED_ID_ALIAS_NAME = "RequiredAuditScenarioId";

const EXPECTED_REQUIRED_SCENARIO_FIELDS = new Map<string, string>([
  ["id", "RequiredAuditScenarioId"],
  ["expectedSources", "readonly RequiredScenarioSource[]"],
  ["caseKind", "RequiredScenarioCaseKind"],
  ["declarationOrigin", "RequiredScenarioDeclarationOrigin"],
  ["syntax", "RequiredScenarioSyntax"],
  ["targetGraph", "RequiredScenarioTargetGraph"],
  ["expectationKind", "RequiredScenarioExpectationKind"],
  ["classification", "RequiredScenarioClassification"],
  ["reasonOrOrigin", "RequiredScenarioReasonOrOrigin"],
  ["contractDestination", "RequiredScenarioContractDestination"],
  ["contractBoundary", "RequiredScenarioContractBoundary"],
  ["contractPayloadSource", "RequiredScenarioPayloadSource"],
  ["requiredCandidateFields", "readonly RequiredScenarioCandidateFieldKey[]"],
  ["expectedExtractorSource", "RequiredScenarioExtractorSource"],
  ["expectedDecisionReason", "RequiredScenarioDecisionReason"],
]);

const REQUIRED_VOCABULARY_ALIAS_NAMES = [
  "RequiredScenarioSource",
  "RequiredScenarioCaseKind",
  "RequiredScenarioDeclarationOrigin",
  "RequiredScenarioSyntax",
  "RequiredScenarioTargetGraph",
  "RequiredScenarioExpectationKind",
  "RequiredScenarioClassification",
  "RequiredScenarioReasonOrOrigin",
  "RequiredScenarioContractDestination",
  "RequiredScenarioContractBoundary",
  "RequiredScenarioPayloadSource",
  "RequiredScenarioCandidateFieldKey",
  "RequiredScenarioExtractorSource",
  "RequiredScenarioDecisionReason",
] as const;

// regex: justified - parses repository source for repository analysis or contract tooling
const normalizeTypeText = (text: string): string => text.replace(/\s+/g, " ").trim();

const issue = (file: string, message: string, node?: ts.Node, sourceFile?: ts.SourceFile): Issue => {
  if (!node || !sourceFile) return { file, message };
  const { line, character } = sourceFile.getLineAndCharacterOfPosition(node.getStart(sourceFile));
  return { file, line: line + 1, column: character + 1, message };
};

const findTypeAlias = (sourceFile: ts.SourceFile, name: string): ts.TypeAliasDeclaration | undefined =>
  sourceFile.statements.find(
    (statement): statement is ts.TypeAliasDeclaration =>
      ts.isTypeAliasDeclaration(statement) && statement.name.text === name,
  );

const findInterface = (sourceFile: ts.SourceFile, name: string): ts.InterfaceDeclaration | undefined =>
  sourceFile.statements.find(
    (statement): statement is ts.InterfaceDeclaration =>
      ts.isInterfaceDeclaration(statement) && statement.name.text === name,
  );

const isRequiredIdBrandAlias = (typeNode: ts.TypeNode): boolean => {
  if (!ts.isIntersectionTypeNode(typeNode)) return false;
  const hasString = typeNode.types.some((member) => member.kind === ts.SyntaxKind.StringKeyword);
  const hasBrandMember = typeNode.types.some(
    (member) =>
      ts.isTypeLiteralNode(member) &&
      member.members.some(
        (typeMember) => ts.isPropertySignature(typeMember) && ts.isComputedPropertyName(typeMember.name),
      ),
  );
  return hasString && hasBrandMember;
};

const isClosedStringLiteralType = (typeNode: ts.TypeNode): boolean => {
  if (ts.isParenthesizedTypeNode(typeNode)) return isClosedStringLiteralType(typeNode.type);
  if (ts.isUnionTypeNode(typeNode)) return typeNode.types.every((member) => isClosedStringLiteralType(member));
  return ts.isLiteralTypeNode(typeNode) && ts.isStringLiteral(typeNode.literal);
};

const propertyNameText = (name: ts.PropertyName): string | undefined => {
  if (ts.isIdentifier(name) || ts.isStringLiteral(name) || ts.isNumericLiteral(name)) return name.text;
  return undefined;
};

const hasReadonlyModifier = (member: ts.PropertySignature): boolean =>
  member.modifiers?.some((modifier) => modifier.kind === ts.SyntaxKind.ReadonlyKeyword) ?? false;

const interfaceFields = (declaration: ts.InterfaceDeclaration): Map<string, ts.PropertySignature> => {
  const fields = new Map<string, ts.PropertySignature>();
  for (const member of declaration.members) {
    if (!ts.isPropertySignature(member)) continue;
    const name = propertyNameText(member.name);
    if (name) fields.set(name, member);
  }
  return fields;
};

const checkIdAlias = (sourceFile: ts.SourceFile, file: string): Issue[] => {
  const idAlias = findTypeAlias(sourceFile, REQUIRED_ID_ALIAS_NAME);
  if (!idAlias) return [issue(file, `${REQUIRED_ID_ALIAS_NAME} type alias is missing`)];
  if (isRequiredIdBrandAlias(idAlias.type)) return [];
  return [
    issue(
      file,
      `${REQUIRED_ID_ALIAS_NAME} must remain a branded string alias, not a plain primitive`,
      idAlias,
      sourceFile,
    ),
  ];
};

const checkRequiredVocabularyAliases = (sourceFile: ts.SourceFile, file: string): Issue[] => {
  const issues: Issue[] = [];
  for (const aliasName of REQUIRED_VOCABULARY_ALIAS_NAMES) {
    const alias = findTypeAlias(sourceFile, aliasName);
    if (!alias) {
      issues.push(issue(file, `${aliasName} type alias is missing`));
      continue;
    }
    if (!isClosedStringLiteralType(alias.type)) {
      issues.push(issue(file, `${aliasName} must remain a closed string literal union`, alias, sourceFile));
    }
  }
  return issues;
};

const checkExpectedField = (
  sourceFile: ts.SourceFile,
  file: string,
  fields: Map<string, ts.PropertySignature>,
  interfaceNode: ts.InterfaceDeclaration,
  field: string,
  expectedType: string,
): Issue[] => {
  const issues: Issue[] = [];
  const member = fields.get(field);
  if (!member) {
    return [issue(file, `${REQUIRED_INTERFACE_NAME}.${field} is missing`, interfaceNode, sourceFile)];
  }
  if (!hasReadonlyModifier(member)) {
    issues.push(issue(file, `${REQUIRED_INTERFACE_NAME}.${field} must be readonly`, member, sourceFile));
  }
  const actualType = member.type ? normalizeTypeText(member.type.getText(sourceFile)) : "";
  if (actualType !== expectedType) {
    issues.push(
      issue(
        file,
        `${REQUIRED_INTERFACE_NAME}.${field} has type '${actualType || "<missing>"}', expected '${expectedType}'`,
        member,
        sourceFile,
      ),
    );
  }
  return issues;
};

const checkRequiredInterface = (sourceFile: ts.SourceFile, file: string): Issue[] => {
  const issues: Issue[] = [];

  const requiredInterface = findInterface(sourceFile, REQUIRED_INTERFACE_NAME);
  if (!requiredInterface) {
    issues.push(issue(file, `${REQUIRED_INTERFACE_NAME} interface is missing`));
    return issues;
  }

  const actualFields = interfaceFields(requiredInterface);
  for (const [field, expectedType] of EXPECTED_REQUIRED_SCENARIO_FIELDS) {
    issues.push(...checkExpectedField(sourceFile, file, actualFields, requiredInterface, field, expectedType));
  }

  for (const field of actualFields.keys()) {
    if (!EXPECTED_REQUIRED_SCENARIO_FIELDS.has(field)) {
      issues.push(
        issue(
          file,
          `${REQUIRED_INTERFACE_NAME}.${field} is not covered by the generated public shape guard`,
          actualFields.get(field),
          sourceFile,
        ),
      );
    }
  }

  return issues;
};

export const runCheckForSource = (source: string, file = DEFAULT_ARTIFACT_PATH): Issue[] => {
  const sourceFile = ts.createSourceFile(file, source, ts.ScriptTarget.Latest, true);
  return [
    ...checkIdAlias(sourceFile, file),
    ...checkRequiredVocabularyAliases(sourceFile, file),
    ...checkRequiredInterface(sourceFile, file),
  ];
};

export const runCheck = (artifactPath: string = DEFAULT_ARTIFACT_PATH): Issue[] => {
  if (!fs.existsSync(artifactPath)) {
    return [{ file: artifactPath, message: "required scenario generated artifact is missing" }];
  }
  return runCheckForSource(fs.readFileSync(artifactPath, "utf8"), artifactPath);
};

if (isCli(import.meta.url)) {
  void runCli(runCheck, "Closed contract widening required scenario public shape is valid.");
}

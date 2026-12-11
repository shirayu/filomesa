import ts from "@typescript/typescript6";
import type {
  AssignmentEvidence,
  CallbackReturnEvidence,
  DestinationEvidence,
  ExpressionWideningScanContext,
  FunctionParameterEvidence,
  FunctionReturnEvidence,
  JsxPropEvidence,
  JsxPropSlotEvidence,
  ObjectPropertyEvidence,
  ObjectPropertyHandoffEvidence,
  ObjectPropertySlotEvidence,
  SpreadToRestEvidence,
  VariableInitializerEvidence,
} from "./widening";
import { parameterSlotForCall } from "./widening-call-parameter-slot";
import { declarationForResolvedSymbol } from "./widening-symbols";

const enclosingFunctionLike = (node: ts.Node): ts.SignatureDeclaration | undefined => {
  let current: ts.Node | undefined = node.parent;
  while (current) {
    if (
      ts.isFunctionDeclaration(current) ||
      ts.isFunctionExpression(current) ||
      ts.isMethodDeclaration(current) ||
      ts.isArrowFunction(current)
    ) {
      return current;
    }
    current = current.parent;
  }
  return undefined;
};

const callExpressionForCallback = (
  fn: ts.SignatureDeclaration,
): { readonly callExpression: ts.CallExpression; readonly argumentIndex: number } | undefined => {
  if (!ts.isArrowFunction(fn) && !ts.isFunctionExpression(fn)) return undefined;
  const parent = fn.parent;
  if (!ts.isCallExpression(parent)) return undefined;
  const argumentIndex = parent.arguments.indexOf(fn);
  if (argumentIndex < 0) return undefined;
  return { callExpression: parent, argumentIndex };
};

const declarationForSymbol = (symbol: ts.Symbol | undefined): ts.Declaration | undefined =>
  symbol?.valueDeclaration ?? symbol?.declarations?.[0];

const calleeDeclarationForCall = (
  callExpression: ts.CallExpression,
  checker: ts.TypeChecker,
): ts.Declaration | undefined => declarationForSymbol(checker.getSymbolAtLocation(callExpression.expression));

const typeNodeForDeclaration = (declaration: ts.Declaration | undefined): ts.TypeNode | undefined => {
  if (!declaration) return undefined;
  if (ts.isVariableDeclaration(declaration) || ts.isParameter(declaration) || ts.isPropertyDeclaration(declaration)) {
    return declaration.type;
  }
  if (
    ts.isFunctionDeclaration(declaration) ||
    ts.isFunctionExpression(declaration) ||
    ts.isMethodDeclaration(declaration) ||
    ts.isArrowFunction(declaration)
  ) {
    return declaration.type;
  }
  if (ts.isPropertySignature(declaration)) return declaration.type;
  if (ts.isTypeAliasDeclaration(declaration)) return declaration.type;
  return undefined;
};

const contextualOrLocationType = (expression: ts.Expression, checker: ts.TypeChecker): ts.Type =>
  checker.getContextualType(expression) ?? checker.getTypeAtLocation(expression);

const callEvidence = (
  expression: ts.Expression,
  callExpression: ts.CallExpression,
  argumentIndex: number,
  checker: ts.TypeChecker,
): FunctionParameterEvidence | SpreadToRestEvidence | undefined => {
  const parameterSlot = parameterSlotForCall(callExpression, argumentIndex, expression, checker);
  const parameterDeclaration =
    parameterSlot.kind === "exact_parameter_slot" || parameterSlot.kind === "unavailable_parameter_slot"
      ? parameterSlot.parameterDeclaration
      : undefined;
  const parameterType = parameterDeclaration
    ? checker.getTypeAtLocation(parameterDeclaration)
    : contextualOrLocationType(expression, checker);
  const calleeDeclaration = calleeDeclarationForCall(callExpression, checker);
  const base = {
    expression,
    targetType: parameterType,
    callExpression,
    argumentIndex,
    parameterSlot,
    calleeDeclaration,
  };
  if (ts.isSpreadElement(expression)) {
    return {
      ...base,
      source: "spread_to_rest_argument",
      restParameterDeclaration:
        parameterDeclaration && ts.isParameter(parameterDeclaration) ? parameterDeclaration : undefined,
    };
  }
  return {
    ...base,
    source: "call_argument",
  };
};

const propertyNameText = (name: ts.PropertyName): string | undefined => {
  if (ts.isIdentifier(name) || ts.isStringLiteral(name) || ts.isNumericLiteral(name)) return name.text;
  return undefined;
};

const isNestedObjectProperty = (objectProperty: ts.PropertyAssignment | ts.ShorthandPropertyAssignment): boolean =>
  ts.isPropertyAssignment(objectProperty.parent.parent);

const objectPropertySlot = (
  objectProperty: ts.PropertyAssignment | ts.ShorthandPropertyAssignment,
  propertyName: string | undefined,
  leafDeclaration: ts.Declaration | undefined,
): ObjectPropertySlotEvidence => {
  if (!propertyName) return { kind: "no_object_property_slot", reason: "dynamic_key" };
  if (isNestedObjectProperty(objectProperty))
    return { kind: "unavailable_object_property_slot", reason: "nested_path" };
  if (!ts.isCallExpression(objectProperty.parent.parent)) {
    return { kind: "no_object_property_slot", reason: "interprocedural_flow" };
  }
  if (!leafDeclaration) return { kind: "unavailable_object_property_slot", reason: "unresolved" };
  return {
    kind: "exact_object_property_slot",
    propertyDeclaration: leafDeclaration,
    propertyTypeNode: typeNodeForDeclaration(leafDeclaration),
  };
};

const objectPropertyOwnerEvidence = (
  parameterDeclaration: ts.Declaration | undefined,
): ObjectPropertyHandoffEvidence | undefined => {
  const typeNode = typeNodeForDeclaration(parameterDeclaration);
  if (!typeNode && !parameterDeclaration) return undefined;
  return { typeNode, declaration: parameterDeclaration };
};

const objectPropertyLeafEvidence = (
  leafDeclaration: ts.Declaration | undefined,
): ObjectPropertyHandoffEvidence | undefined => {
  const typeNode = typeNodeForDeclaration(leafDeclaration);
  if (!typeNode && !leafDeclaration) return undefined;
  return { typeNode, declaration: leafDeclaration };
};

const objectPropertyEvidence = (
  expression: ts.Expression,
  objectProperty: ts.PropertyAssignment | ts.ShorthandPropertyAssignment,
  checker: ts.TypeChecker,
): ObjectPropertyEvidence => {
  const objectLiteral = objectProperty.parent;
  const propertyName = propertyNameText(objectProperty.name);
  const ownerType = checker.getContextualType(objectLiteral);
  const leafSymbol = propertyName ? ownerType?.getProperty(propertyName) : undefined;
  const leafDeclaration = declarationForSymbol(leafSymbol);
  const callExpression = ts.isCallExpression(objectLiteral.parent) ? objectLiteral.parent : undefined;
  const argumentIndex = callExpression?.arguments.indexOf(objectLiteral);
  const signature = callExpression ? checker.getResolvedSignature(callExpression) : undefined;
  const parameterSymbol =
    argumentIndex !== undefined && argumentIndex >= 0 ? signature?.parameters[argumentIndex] : undefined;
  const parameterDeclaration = declarationForSymbol(parameterSymbol);
  const propertySlot = objectPropertySlot(objectProperty, propertyName, leafDeclaration);
  const ownerEvidence = objectPropertyOwnerEvidence(parameterDeclaration);
  const leafEvidence = objectPropertyLeafEvidence(leafDeclaration);
  return {
    expression,
    source: "object_property",
    targetType: leafSymbol
      ? checker.getTypeOfSymbolAtLocation(leafSymbol, expression)
      : contextualOrLocationType(expression, checker),
    objectProperty,
    propertyName,
    propertySlot,
    ownerEvidence,
    leafEvidence,
    containingCallExpression: callExpression,
    argumentIndex: argumentIndex !== undefined && argumentIndex >= 0 ? argumentIndex : undefined,
    parameterDeclaration,
    calleeDeclaration: callExpression ? calleeDeclarationForCall(callExpression, checker) : undefined,
  };
};

const jsxPropSlot = (
  tagName: ts.JsxTagNameExpression,
  propDeclaration: ts.Declaration | undefined,
  componentDeclaration: ts.Declaration | undefined,
): JsxPropSlotEvidence => {
  if (!ts.isIdentifier(tagName)) return { kind: "no_jsx_prop_slot", reason: "namespace_or_member_jsx" };
  if (!propDeclaration || !componentDeclaration) return { kind: "no_jsx_prop_slot", reason: "unresolved" };
  return {
    kind: "exact_jsx_prop_slot",
    propDeclaration,
    componentDeclaration,
    propTypeNode: typeNodeForDeclaration(propDeclaration),
  };
};

const jsxPropEvidence = (
  expression: ts.Expression,
  jsxAttribute: ts.JsxAttribute,
  checker: ts.TypeChecker,
): JsxPropEvidence | undefined => {
  const propsOwner = jsxAttribute.parent.parent;
  if (!ts.isJsxSelfClosingElement(propsOwner) && !ts.isJsxOpeningElement(propsOwner)) return undefined;
  const tagName = propsOwner.tagName;
  const componentSymbol = checker.getSymbolAtLocation(tagName);
  const propName = ts.isIdentifier(jsxAttribute.name) ? jsxAttribute.name.text : jsxAttribute.name.getText();
  const propsType = checker.getContextualType(jsxAttribute.parent);
  const propSymbol = propsType?.getProperty(propName);
  const propDeclaration = declarationForSymbol(propSymbol);
  const componentDeclaration = declarationForResolvedSymbol(componentSymbol, checker);
  return {
    expression,
    source: "jsx_prop",
    targetType: propSymbol
      ? checker.getTypeOfSymbolAtLocation(propSymbol, expression)
      : contextualOrLocationType(expression, checker),
    jsxAttribute,
    propName,
    tagName,
    propSlot: jsxPropSlot(tagName, propDeclaration, componentDeclaration),
  };
};

export const destinationEvidenceForExpression = (
  expression: ts.Expression,
  context: ExpressionWideningScanContext,
): DestinationEvidence | undefined => {
  const { checker } = context;
  const { parent } = expression;
  return (
    variableInitializerEvidence(expression, parent, checker) ??
    assignmentEvidence(expression, parent, checker) ??
    returnStatementEvidence(expression, parent, checker) ??
    arrowBodyEvidence(expression, parent, checker) ??
    callArgumentEvidence(expression, parent, checker) ??
    objectLiteralMemberEvidence(expression, parent, checker) ??
    jsxAttributeEvidence(expression, parent, checker)
  );
};

const variableInitializerEvidence = (
  expression: ts.Expression,
  parent: ts.Node,
  checker: ts.TypeChecker,
): VariableInitializerEvidence | undefined => {
  if (!ts.isVariableDeclaration(parent) || parent.initializer !== expression) return undefined;
  return {
    expression,
    source: "variable_initializer",
    targetType: parent.type ? checker.getTypeFromTypeNode(parent.type) : checker.getTypeAtLocation(parent.name),
    ownerTypeNode: parent.type,
    ownerDeclaration: parent,
    leafTypeNode: parent.type,
    leafDeclaration: parent,
    variableDeclaration: parent,
  };
};

const assignmentEvidence = (
  expression: ts.Expression,
  parent: ts.Node,
  checker: ts.TypeChecker,
): AssignmentEvidence | undefined => {
  if (!ts.isBinaryExpression(parent)) return undefined;
  if (parent.right !== expression || parent.operatorToken.kind !== ts.SyntaxKind.EqualsToken) return undefined;
  const targetDeclaration = declarationForSymbol(checker.getSymbolAtLocation(parent.left));
  const targetTypeNode = typeNodeForDeclaration(targetDeclaration);
  return {
    expression,
    source: "assignment_rhs",
    targetType: checker.getTypeAtLocation(parent.left),
    ownerTypeNode: targetTypeNode,
    ownerDeclaration: targetDeclaration,
    leafTypeNode: targetTypeNode,
    leafDeclaration: targetDeclaration,
    assignment: parent,
  };
};

const returnStatementEvidence = (
  expression: ts.Expression,
  parent: ts.Node,
  checker: ts.TypeChecker,
): FunctionReturnEvidence | CallbackReturnEvidence | undefined => {
  if (!ts.isReturnStatement(parent) || parent.expression !== expression) return undefined;
  const functionLike = enclosingFunctionLike(parent);
  if (!functionLike) return undefined;
  const callback = callExpressionForCallback(functionLike);
  if (callback && (ts.isArrowFunction(functionLike) || ts.isFunctionExpression(functionLike))) {
    return callbackReturnEvidence(expression, functionLike, callback, checker);
  }
  return functionReturnEvidence(expression, functionLike, "return_statement", checker);
};

const arrowBodyEvidence = (
  expression: ts.Expression,
  parent: ts.Node,
  checker: ts.TypeChecker,
): FunctionReturnEvidence | CallbackReturnEvidence | undefined => {
  if (!ts.isArrowFunction(parent) || parent.body !== expression) return undefined;
  const callback = callExpressionForCallback(parent);
  if (callback) return callbackReturnEvidence(expression, parent, callback, checker);
  return functionReturnEvidence(expression, parent, "arrow_expression_body", checker);
};

const callbackReturnEvidence = (
  expression: ts.Expression,
  callbackFunction: ts.ArrowFunction | ts.FunctionExpression,
  callback: { readonly callExpression: ts.CallExpression; readonly argumentIndex: number },
  checker: ts.TypeChecker,
): CallbackReturnEvidence => ({
  expression,
  source: "callback_return",
  targetType: contextualOrLocationType(expression, checker),
  ownerTypeNode: callbackFunction.type,
  ownerDeclaration: callbackFunction,
  leafTypeNode: callbackFunction.type,
  leafDeclaration: callbackFunction,
  callbackFunction,
  callExpression: callback.callExpression,
  argumentIndex: callback.argumentIndex,
});

const functionReturnEvidence = (
  expression: ts.Expression,
  functionLike: ts.SignatureDeclaration,
  source: "return_statement" | "arrow_expression_body",
  checker: ts.TypeChecker,
): FunctionReturnEvidence => ({
  expression,
  source,
  targetType: functionLike.type
    ? checker.getTypeFromTypeNode(functionLike.type)
    : contextualOrLocationType(expression, checker),
  ownerTypeNode: functionLike.type,
  ownerDeclaration: functionLike,
  leafTypeNode: functionLike.type,
  leafDeclaration: functionLike,
  functionLike,
});

const callArgumentEvidence = (
  expression: ts.Expression,
  parent: ts.Node,
  checker: ts.TypeChecker,
): FunctionParameterEvidence | SpreadToRestEvidence | undefined => {
  if (ts.isCallExpression(parent)) {
    const argumentIndex = parent.arguments.indexOf(expression);
    if (argumentIndex < 0) return undefined;
    return callEvidence(expression, parent, argumentIndex, checker);
  }
  if (!ts.isArrayLiteralExpression(parent) || !parent.elements.includes(expression)) return undefined;
  const callExpression = parent.parent;
  if (!ts.isCallExpression(callExpression)) return undefined;
  const argumentIndex = callExpression.arguments.indexOf(parent);
  if (argumentIndex < 0) return undefined;
  return callEvidence(expression, callExpression, argumentIndex, checker);
};

const objectLiteralMemberEvidence = (
  expression: ts.Expression,
  parent: ts.Node,
  checker: ts.TypeChecker,
): ObjectPropertyEvidence | undefined => {
  if (ts.isPropertyAssignment(parent) && parent.initializer === expression) {
    return objectPropertyEvidence(expression, parent, checker);
  }
  if (ts.isShorthandPropertyAssignment(parent) && parent.name === expression) {
    return objectPropertyEvidence(expression, parent, checker);
  }
  return undefined;
};

const jsxAttributeEvidence = (
  expression: ts.Expression,
  parent: ts.Node,
  checker: ts.TypeChecker,
): JsxPropEvidence | undefined => {
  if (!ts.isJsxExpression(parent) || parent.expression !== expression) return undefined;
  const attribute = parent.parent;
  if (!ts.isJsxAttribute(attribute)) return undefined;
  return jsxPropEvidence(expression, attribute, checker);
};

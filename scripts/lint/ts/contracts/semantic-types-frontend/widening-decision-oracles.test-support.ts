export interface DecisionIssuePosition {
  readonly line: number;
  readonly column: number;
}

/**
 * Independent public-Issue position oracle for every inventory row whose base
 * decision emits CCW000. Values are owned by the row fixtures, not derived from
 * the candidate node or issueAt().
 */
export const DECISION_ISSUE_POSITIONS: Readonly<Record<string, DecisionIssuePosition>> = {
  "direct-variable-initializer": { line: 1, column: 131 },
  "direct-assignment-rhs": { line: 1, column: 136 },
  "direct-return-statement": { line: 1, column: 142 },
  "direct-arrow-body": { line: 1, column: 136 },
  "direct-call-argument": { line: 1, column: 162 },
  "direct-object-property": { line: 1, column: 182 },
  "direct-jsx-prop-self-closing": { line: 7, column: 119 },
  "direct-jsx-prop-opening": { line: 7, column: 119 },
  "direct-callback-return": { line: 1, column: 181 },
  "literal-union-call-argument": { line: 1, column: 165 },
  "same-file-alias-call-argument": { line: 1, column: 182 },
  "same-file-alias-object-property": { line: 1, column: 202 },
  "imported-alias-variable": { line: 1, column: 191 },
  "imported-alias-object-property": { line: 1, column: 236 },
  "imported-alias-jsx-props": { line: 7, column: 168 },
  "object-shorthand-property": { line: 1, column: 180 },
  "resolved-overload-call": { line: 1, column: 208 },
  "optional-parameter-call": { line: 1, column: 163 },
};

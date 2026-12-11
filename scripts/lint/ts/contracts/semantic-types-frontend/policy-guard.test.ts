import { createHash } from "node:crypto";
import fs from "node:fs";
import path from "node:path";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { loadSemanticTypesPolicy } from "./policy-guard";
import { setupTestRoot, teardownTestRoot } from "./test-helpers";

type JsonObject = { [key: string]: unknown };

const isRecord = (value: unknown): value is JsonObject => typeof value === "object" && value !== null;

const policyFile = (root: string): string => path.join(root, "config/policy/semantic-types.json");
const contractFile = (root: string): string => path.join(root, "config/schema/semantic-types-policy.gen.json");

const readJson = (file: string): JsonObject => {
  const value: unknown = JSON.parse(fs.readFileSync(file, "utf8"));
  if (!isRecord(value)) throw new Error(`expected object fixture: ${file}`);
  return value;
};

const arrayItem = (value: JsonObject, property: string, index: number): JsonObject => {
  const items = value[property];
  if (!Array.isArray(items) || !isRecord(items[index])) throw new Error(`missing fixture row ${property}[${index}]`);
  return items[index];
};

const writeContract = (root: string, contract: JsonObject): void => {
  const contractText = JSON.stringify(contract);
  fs.writeFileSync(contractFile(root), contractText);
  fs.writeFileSync(
    path.join(root, "config/schema/semantic-types-policy.gen.sha256"),
    `${createHash("sha256").update(contractText, "utf8").digest("hex")}\n`,
  );
};

type ContractMutation = readonly [string, (contract: JsonObject) => void];

const recordAtPath = (value: JsonObject, pathParts: readonly string[]): JsonObject => {
  let current: unknown = value;
  for (const part of pathParts) {
    if (!isRecord(current)) throw new Error(`missing contract path: ${pathParts.join(".")}`);
    current = current[part];
  }
  if (!isRecord(current)) throw new Error(`missing contract object: ${pathParts.join(".")}`);
  return current;
};

const addPropertyRowMutations = (
  properties: JsonObject,
  nodePath: readonly string[],
  mutations: ContractMutation[],
  visit: (node: JsonObject, nodePath: readonly string[]) => void,
): void => {
  for (const key of Object.keys(properties)) {
    const propertyPath = [...nodePath, "properties", key];
    mutations.push([
      `schema property row deletion: ${propertyPath.join(".")}`,
      (contract) => {
        const parent = recordAtPath(contract, propertyPath.slice(0, -1));
        delete parent[key];
      },
    ]);
    const child = properties[key];
    if (isRecord(child)) visit(child, propertyPath);
  }
};

const visitSchemaProperties = (node: JsonObject, nodePath: readonly string[], mutations: ContractMutation[]): void => {
  if (isRecord(node.properties))
    addPropertyRowMutations(node.properties, nodePath, mutations, (child, childPath) => {
      visitSchemaProperties(child, childPath, mutations);
    });
  if (isRecord(node.$defs)) {
    for (const [key, definition] of Object.entries(node.$defs)) {
      if (isRecord(definition)) visitSchemaProperties(definition, [...nodePath, "$defs", key], mutations);
    }
  }
  if (isRecord(node.items)) visitSchemaProperties(node.items, [...nodePath, "items"], mutations);
};

const contractRowMutationMatrix = (): readonly ContractMutation[] => {
  const source = readJson(path.resolve(process.cwd(), "config/schema/semantic-types-policy.gen.json"));
  const mutations: ContractMutation[] = [];
  const schema = source.schema;
  if (!isRecord(schema) || !Array.isArray(schema.required)) throw new Error("missing schema fixture");
  schema.required.forEach((key, index) => {
    mutations.push([
      `required row deletion: ${key}`,
      (contract) => {
        const target = contract.schema;
        if (!isRecord(target) || !Array.isArray(target.required)) throw new Error("missing schema fixture");
        target.required.splice(index, 1);
      },
    ]);
  });
  visitSchemaProperties(schema, ["schema"], mutations);

  if (!Array.isArray(source.invariants)) throw new Error("missing invariant fixture");
  source.invariants.forEach((_invariant, index) => {
    mutations.push([
      `invariant row deletion: ${index}`,
      (contract) => {
        if (!Array.isArray(contract.invariants)) throw new Error("missing invariant fixture");
        contract.invariants.splice(index, 1);
      },
    ]);
  });
  return mutations;
};

describe("semantic policy Pydantic contract guard", () => {
  let root: string;

  beforeEach(() => {
    root = setupTestRoot();
  });

  afterEach(() => {
    teardownTestRoot(root);
  });

  const expectPolicyMutation = (mutate: (policy: JsonObject) => void, expected: string): void => {
    const policyPath = policyFile(root);
    const policy = readJson(policyPath);
    mutate(policy);
    fs.writeFileSync(policyPath, JSON.stringify(policy));
    expect(() => loadSemanticTypesPolicy(root)).toThrow(expected);
  };

  it("accepts the complete fixture policy", () => {
    expect(loadSemanticTypesPolicy(root).identifiers).toHaveLength(6);
  });

  it.each([
    ["missing top-level field", (policy: JsonObject) => delete policy.schema_version, "is required"],
    ["extra top-level field", (policy: JsonObject) => (policy.unexpected = true), "extra Pydantic-forbidden field"],
    [
      "wrong nested type",
      (policy: JsonObject) => (arrayItem(policy, "identifiers", 0).names = "session_id"),
      "must be a array",
    ],
    ["closed enum", (policy: JsonObject) => (arrayItem(policy, "identifiers", 0).runtime = "decimal"), "Pydantic enum"],
    ["pattern", (policy: JsonObject) => (arrayItem(policy, "identifiers", 0).category = "Session"), "Pydantic pattern"],
    ["minimum", (policy: JsonObject) => (arrayItem(policy, "identifiers", 0).boundaries = []), "Pydantic minimum"],
    [
      "property name minimum",
      (policy: JsonObject) => {
        const budget = policy.frontend_exemption_budget;
        if (!isRecord(budget) || !isRecord(budget.by_reason)) throw new Error("missing budget fixture");
        budget.by_reason[""] = 0;
      },
      "minimum length",
    ],
    ["array item type", (policy: JsonObject) => (arrayItem(policy, "identifiers", 0).names = [42]), "must be a string"],
    [
      "numeric minimum",
      (policy: JsonObject) => {
        const budget = policy.frontend_exemption_budget;
        if (!isRecord(budget)) throw new Error("missing budget fixture");
        budget.max_total = -1;
      },
      "below the Pydantic minimum",
    ],
    [
      "mapping value type",
      (policy: JsonObject) => {
        const budget = policy.frontend_exemption_budget;
        if (!isRecord(budget) || !isRecord(budget.by_reason)) throw new Error("missing budget fixture");
        budget.by_reason["workflow-run id"] = "1";
      },
      "must be a integer",
    ],
    [
      "pattern property value type",
      (policy: JsonObject) => {
        const diagnosticCodes = policy.diagnostic_codes;
        if (!isRecord(diagnosticCodes)) throw new Error("missing diagnostic code fixture");
        diagnosticCodes.SEMTYP001 = 1;
      },
      "must be a string",
    ],
    ["length", (policy: JsonObject) => (arrayItem(policy, "identifiers", 0).owner = ""), "minimum length"],
    [
      "duplicate category",
      (policy: JsonObject) => (arrayItem(policy, "identifiers", 1).category = "session"),
      "must be unique",
    ],
    [
      "duplicate nested name",
      (policy: JsonObject) => (arrayItem(policy, "identifiers", 1).names = ["session_id"]),
      "must be unique",
    ],
    [
      "duplicate enforcement scope",
      (policy: JsonObject) => (arrayItem(policy, "identifiers", 0).enforcement_scope = ["frontend", "frontend"]),
      "must be unique per item",
    ],
    [
      "uppercase backend name",
      (policy: JsonObject) => (arrayItem(policy, "identifiers", 0).names = ["Session_Id"]),
      "uppercase values",
    ],
    [
      "blank decision note",
      (policy: JsonObject) => (arrayItem(policy, "identifiers", 0).decision_notes = [" "]),
      "blank values",
    ],
    [
      "negative budget",
      (policy: JsonObject) => {
        const budget = policy.frontend_exemption_budget;
        if (!isRecord(budget) || !isRecord(budget.by_reason)) throw new Error("missing budget fixture");
        budget.by_reason.invalid = -1;
      },
      "below the Pydantic minimum",
    ],
    [
      "duplicate structured context",
      (policy: JsonObject) => {
        policy.backend_structured_contexts = [
          { kind: "fastapi_route_parameter", names: ["session_id"] },
          { kind: "fastapi_route_parameter", names: ["session_id"] },
        ];
      },
      "duplicate Pydantic composite",
    ],
    [
      "frontend brand scope invariant",
      (policy: JsonObject) => (arrayItem(policy, "identifiers", 0).enforcement_scope = ["backend"]),
      "cross-field invariant",
    ],
    [
      "relation reference invariant",
      (policy: JsonObject) => (arrayItem(policy, "forbidden_frontend_casts", 0).to_type = "UnknownBrand"),
      "unknown frontend semantic type",
    ],
  ])("rejects $0", (_name, mutate, expected) => {
    expectPolicyMutation(mutate, expected);
  });

  it("rejects a malformed or mutated checker artifact before scanning", () => {
    const contractPath = contractFile(root);
    const contract = readJson(contractPath);
    delete contract.schema;
    writeContract(root, contract);

    expect(() => loadSemanticTypesPolicy(root)).toThrow("semantic policy contract artifact is malformed");
  });

  it("rejects a non-schema propertyNames contract before scanning", () => {
    const contract = readJson(contractFile(root));
    const byReasonSchema = recordAtPath(contract, [
      "schema",
      "$defs",
      "FrontendExemptionBudget",
      "properties",
      "by_reason",
    ]);
    byReasonSchema.propertyNames = "invalid";
    writeContract(root, contract);

    expect(() => loadSemanticTypesPolicy(root)).toThrow("semantic policy contract artifact is malformed");
  });

  it.each(contractRowMutationMatrix())("rejects a coherent valid-shape artifact mutation: %s", (_name, mutate) => {
    const contract = readJson(contractFile(root));
    mutate(contract);
    writeContract(root, contract);

    expect(() => loadSemanticTypesPolicy(root)).toThrow("does not match the bundled contract");
  });
});

import { describe, expect, it } from "vitest";
import type { ModelResponse } from "@/types/api/types.gen";
import { trustedModelAnnotationKey, trustedModelMatchKey, trustedWireModelId } from "@/types/semantic-types.gen";
import type { ModelGroup } from "@/utils/modelGrouping";
import { flattenModelSelectRows } from "./modelSelectRows";

const createModel = (id: string): ModelResponse => ({
  id: trustedWireModelId(id),
  name: id,
  created: 0,
  object: "model",
  owned_by: "test",
  canonical_model_key: trustedModelAnnotationKey(`mk1:${id}:aaaaaaaa`),
  model_match_key: trustedModelMatchKey(`mm1:${id}`),
});

const modelA = createModel("model-a");
const modelB = createModel("model-b");
const modelC = createModel("model-c");
const groups: ModelGroup[] = [
  { key: "first", label: "First", models: [modelA, modelB] },
  { key: "second", label: "Second", models: [modelC] },
];

const projectRows = (rows: ReturnType<typeof flattenModelSelectRows>) =>
  rows.map((row) => (row.kind === "model" ? `${row.kind}:${row.model.id}` : `${row.kind}:${row.key}`));

describe("flattenModelSelectRows", () => {
  it.each([
    {
      name: "keeps ungrouped filtered order",
      options: {
        groups: [{ key: "", label: "", models: [modelB, modelA] }],
        showGroupHeaders: false,
        collapsedGroups: new Set<string>(),
        pinMarkedModelsFirst: false,
        hasVisibleMatches: true,
        isFavorite: () => false,
      },
      expected: ["model:model-b", "model:model-a"],
    },
    {
      name: "emits expanded headers and supplied model order",
      options: {
        groups,
        showGroupHeaders: true,
        collapsedGroups: new Set<string>(),
        pinMarkedModelsFirst: false,
        hasVisibleMatches: true,
        isFavorite: () => false,
      },
      expected: [
        "group-header:group-header:first",
        "model:model-a",
        "model:model-b",
        "group-header:group-header:second",
        "model:model-c",
      ],
    },
    {
      name: "emits only favorites for a collapsed pinned group",
      options: {
        groups,
        showGroupHeaders: true,
        collapsedGroups: new Set(["first"]),
        pinMarkedModelsFirst: true,
        hasVisibleMatches: true,
        isFavorite: (model: ModelResponse) => model.id === modelB.id,
      },
      expected: [
        "group-header:group-header:first",
        "model:model-b",
        "group-header:group-header:second",
        "model:model-c",
      ],
    },
    {
      name: "emits no models for a collapsed group without pin-first",
      options: {
        groups,
        showGroupHeaders: true,
        collapsedGroups: new Set(["first"]),
        pinMarkedModelsFirst: false,
        hasVisibleMatches: true,
        isFavorite: () => true,
      },
      expected: ["group-header:group-header:first", "group-header:group-header:second", "model:model-c"],
    },
    {
      name: "emits the empty row only when there are no matches",
      options: {
        groups: [],
        showGroupHeaders: true,
        collapsedGroups: new Set<string>(),
        pinMarkedModelsFirst: false,
        hasVisibleMatches: false,
        isFavorite: () => false,
      },
      expected: ["empty:empty"],
    },
  ])("$name", ({ options, expected }) => {
    expect(projectRows(flattenModelSelectRows(options))).toEqual(expected);
  });
});

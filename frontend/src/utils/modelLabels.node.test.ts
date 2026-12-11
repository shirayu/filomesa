import { describe, expect, it } from "vitest";
import { buildModelLabelId } from "@/test/utils/semantic-type-builders";
import type { ModelLabelDefinition } from "@/types/api/types.gen";
import { compareModelLabels, getModelLabelAccessibleName } from "./modelLabels";

const label = (overrides: Partial<ModelLabelDefinition>): ModelLabelDefinition => ({
  label_id: buildModelLabelId("label-a"),
  name: "",
  icon: null,
  description: null,
  group_id: null,
  ...overrides,
});

describe("modelLabels", () => {
  it("builds accessible names from icon and fallback text when name is blank", () => {
    expect(getModelLabelAccessibleName(label({ label_id: buildModelLabelId("label-x"), icon: "★" }))).toBe(
      "★ Label label-x",
    );
  });

  it("falls back to label id when name and icon are blank", () => {
    expect(getModelLabelAccessibleName(label({ label_id: buildModelLabelId("label-y"), name: " ", icon: " " }))).toBe(
      "Label label-y",
    );
  });

  it("sorts by icon when names match and by label id when visible text matches", () => {
    const labels = [
      label({ label_id: buildModelLabelId("label-c"), name: "Core", icon: "z" }),
      label({ label_id: buildModelLabelId("label-b"), name: "Core", icon: "a" }),
      label({ label_id: buildModelLabelId("label-a"), name: "Core", icon: "a" }),
    ];

    expect([...labels].sort(compareModelLabels).map((item) => item.label_id)).toEqual([
      "label-a",
      "label-b",
      "label-c",
    ]);
  });
});

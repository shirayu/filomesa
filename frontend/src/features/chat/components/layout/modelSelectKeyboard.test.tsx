import { fireEvent, render, waitFor } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import type { ModelResponse } from "@/types/api/types.gen";
import { trustedModelAnnotationKey, trustedModelMatchKey, trustedWireModelId } from "@/types/semantic-types.gen";
import type { ModelSelectRow } from "./modelSelectRows";
import { useModelSelectVirtualization } from "./useModelSelectVirtualization";

const createModel = (id: string): ModelResponse => ({
  id: trustedWireModelId(id),
  name: id,
  created: 0,
  object: "model",
  owned_by: "test",
  canonical_model_key: trustedModelAnnotationKey(`mk1:${id}:aaaaaaaa`),
  model_match_key: trustedModelMatchKey(`mm1:${id}`),
});

const rows: ModelSelectRow[] = [
  {
    kind: "group-header",
    key: "group-header:first",
    groupKey: "first",
    label: "First",
    count: 1,
    isCollapsed: false,
  },
  {
    kind: "model",
    key: "model:first-model",
    groupKey: "first",
    model: createModel("first-model"),
    isPinned: false,
  },
  {
    kind: "group-header",
    key: "group-header:second",
    groupKey: "second",
    label: "Second",
    count: 1,
    isCollapsed: false,
  },
  {
    kind: "model",
    key: "model:second-model",
    groupKey: "second",
    model: createModel("second-model"),
    isPinned: false,
  },
];

const KeyboardHarness = () => {
  const { handleListKeyDown } = useModelSelectVirtualization(rows);
  return (
    <fieldset onKeyDown={handleListKeyDown}>
      {rows.map((row) => (
        <div key={row.key} data-model-select-row-key={row.key}>
          {row.kind === "group-header" ? (
            <button type="button">{row.label}</button>
          ) : row.kind === "model" ? (
            <>
              <button type="button">{row.model.id}</button>
              <button type="button">Annotate {row.model.id}</button>
            </>
          ) : null}
        </div>
      ))}
    </fieldset>
  );
};

describe("model selector keyboard navigation", () => {
  it("moves forward from a model row to the next group header", async () => {
    const { getByRole } = render(<KeyboardHarness />);
    const firstModelAnnotation = getByRole("button", { name: "Annotate first-model" });
    const secondGroupHeader = getByRole("button", { name: "Second" });

    firstModelAnnotation.focus();
    fireEvent.keyDown(firstModelAnnotation, { key: "Tab" });

    await waitFor(() => expect(secondGroupHeader).toHaveFocus());
  });

  it("moves in reverse from a group header to the previous model row's last control", async () => {
    const { getByRole } = render(<KeyboardHarness />);
    const secondGroupHeader = getByRole("button", { name: "Second" });
    const firstModelAnnotation = getByRole("button", { name: "Annotate first-model" });

    secondGroupHeader.focus();
    fireEvent.keyDown(secondGroupHeader, { key: "Tab", shiftKey: true });

    await waitFor(() => expect(firstModelAnnotation).toHaveFocus());
  });
});

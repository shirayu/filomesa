import { screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { buildModelAnnotationKey } from "@/test/utils/semantic-type-builders";
import { render } from "@/test/utils/test-utils";
import { ModelTransferPanelDialogs } from "./ModelTransferPanelDialogs";

describe("ModelTransferPanelDialogs", () => {
  it("uses the destructive variant for model deletion", () => {
    render(
      <ModelTransferPanelDialogs
        copyDialog={{
          pending: null,
          fieldsConfig: {
            selectedFields: ["alias"],
            conflictPolicy: "merge",
            onFieldToggle: vi.fn(),
            onConflictPolicyChange: vi.fn(),
          },
          isCopying: false,
          onCopyConfirm: vi.fn(),
          onCopyCancel: vi.fn(),
        }}
        deleteDialog={{
          pendingDeleteKeys: [buildModelAnnotationKey("mk1:model:aaaaaaaa")],
          isDeleting: false,
          onDeleteConfirm: vi.fn(),
          onDeleteCancel: vi.fn(),
        }}
      />,
    );

    expect(screen.getByRole("button", { name: "Delete" })).toHaveClass("bg-destructive");
  });
});

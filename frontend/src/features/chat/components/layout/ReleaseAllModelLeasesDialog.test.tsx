import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { createTestTranslator } from "@/test/utils/translation";
import { trustedWireModelId } from "@/types/semantic-types.gen";
import { ReleaseAllModelLeasesDialog } from "./ReleaseAllModelLeasesDialog";

const modelId = trustedWireModelId("test-model");

describe("ReleaseAllModelLeasesDialog", () => {
  it("passes the model name to the description interpolation", () => {
    render(
      <ReleaseAllModelLeasesDialog
        modelId={modelId}
        models={[]}
        loading={false}
        conflict={false}
        onConfirm={vi.fn()}
        onClose={vi.fn()}
        t={createTestTranslator({ "chat.models.releaseAllDescription": "chat.models.releaseAllDescription:{{model}}" })}
      />,
    );

    expect(screen.getByRole("alertdialog")).toHaveAccessibleDescription(
      /chat\.models\.releaseAllDescription:test-model/,
    );
  });

  it("shows the re-confirmation message after a conflict", () => {
    render(
      <ReleaseAllModelLeasesDialog
        modelId={modelId}
        models={[]}
        loading={false}
        conflict
        onConfirm={vi.fn()}
        onClose={vi.fn()}
        t={createTestTranslator()}
      />,
    );

    expect(screen.getByRole("alertdialog")).toHaveAccessibleDescription(/chat\.models\.releaseAllConflict/);
  });
});

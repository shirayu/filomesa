import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import {
  resolveStructuredOutput,
  STRUCTURED_OUTPUT_MODE,
  type StructuredOutputDraft,
} from "../parameters/structuredOutput/structuredOutput";
import type { StructuredOutputSelection } from "../parameters/structuredOutput/useStructuredOutputSelection";
import { StructuredOutputSection } from "./StructuredOutputSection";

vi.mock("react-i18next", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-i18next")>()),
  useTranslation: () => ({ t: (key: string) => key }),
}));

const selectionFor = (draft: StructuredOutputDraft): StructuredOutputSelection => ({
  draft,
  resolution: resolveStructuredOutput(draft),
  isActive: draft.mode !== STRUCTURED_OUTPUT_MODE.DEFAULT,
  setMode: vi.fn(),
  setSchemaText: vi.fn(),
});

describe("StructuredOutputSection schema editor", () => {
  it("reformats a valid schema in the input itself", () => {
    const selection = selectionFor({ mode: STRUCTURED_OUTPUT_MODE.JSON_SCHEMA, schemaText: '{"type":"object"}' });
    render(<StructuredOutputSection selection={selection} />);

    fireEvent.click(screen.getByRole("button", { name: "common.actions.formatJson" }));

    expect(selection.setSchemaText).toHaveBeenCalledWith('{\n  "type": "object"\n}');
  });

  it("shows the editor only for the JSON Schema mode", () => {
    render(
      <StructuredOutputSection
        selection={selectionFor({ mode: STRUCTURED_OUTPUT_MODE.JSON_OBJECT, schemaText: '{"type":"object"}' })}
      />,
    );

    expect(screen.queryByRole("textbox")).not.toBeInTheDocument();
  });
});

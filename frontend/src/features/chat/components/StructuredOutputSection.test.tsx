import { render, screen } from "@testing-library/react";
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

describe("StructuredOutputSection schema preview", () => {
  it("shows the schema pretty-printed when it is valid", () => {
    render(
      <StructuredOutputSection
        selection={selectionFor({ mode: STRUCTURED_OUTPUT_MODE.JSON_SCHEMA, schemaText: '{"type":"object"}' })}
      />,
    );

    expect(screen.getByTestId("structured-output-schema-preview").textContent).toBe('{\n  "type": "object"\n}');
  });

  it("hides the preview for an invalid schema and for other modes", () => {
    const invalid = render(
      <StructuredOutputSection
        selection={selectionFor({ mode: STRUCTURED_OUTPUT_MODE.JSON_SCHEMA, schemaText: "{" })}
      />,
    );
    expect(screen.queryByTestId("structured-output-schema-preview")).not.toBeInTheDocument();
    invalid.unmount();

    render(
      <StructuredOutputSection
        selection={selectionFor({ mode: STRUCTURED_OUTPUT_MODE.JSON_OBJECT, schemaText: '{"type":"object"}' })}
      />,
    );
    expect(screen.queryByTestId("structured-output-schema-preview")).not.toBeInTheDocument();
  });
});

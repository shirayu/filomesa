import { fireEvent, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { render } from "@/test/utils/test-utils";
import { trustedTokenCount, trustedWireModelId } from "@/types/semantic-types.gen";
import { DEFAULT_MODEL_SELECTOR_SETTINGS } from "@/utils/modelMeta";
import { ModelSelectorSettingsSection } from "./ModelSelectorSettings";

const t = (key: string) => (key === "settings.defaults.noOverrides" ? "no overrides" : key);

describe("ModelSelectorSettingsSection", () => {
  it("renders only the current selector settings and context override editor", () => {
    render(
      <ModelSelectorSettingsSection
        settings={DEFAULT_MODEL_SELECTOR_SETTINGS}
        category="models"
        onChange={vi.fn()}
        onHasErrors={vi.fn()}
        t={t}
      />,
    );

    expect(screen.getByText("settings.groups.modelSelector")).toBeInTheDocument();
    expect(screen.getByText("settings.fields.contextWindowOverrides")).toBeInTheDocument();
    expect(screen.queryByText(/family|size|tester/i)).not.toBeInTheDocument();
  });

  it("offers to clear the overrides because the shipped default is an empty list", () => {
    const onChange = vi.fn();
    const withOverride = {
      ...DEFAULT_MODEL_SELECTOR_SETTINGS,
      contextWindowOverrides: [
        { model_id: trustedWireModelId("openai/gpt-4"), context_window_tokens: trustedTokenCount(8192) },
      ],
    };
    render(
      <ModelSelectorSettingsSection
        settings={withOverride}
        category="models"
        onChange={onChange}
        onHasErrors={vi.fn()}
        t={t}
      />,
    );

    expect(screen.getByText("Default: no overrides")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Reset to default" }));

    expect(onChange).toHaveBeenCalledWith({ ...withOverride, contextWindowOverrides: [] });
  });

  it("does not offer a reset when no overrides are set", () => {
    render(
      <ModelSelectorSettingsSection
        settings={DEFAULT_MODEL_SELECTOR_SETTINGS}
        category="models"
        onChange={vi.fn()}
        onHasErrors={vi.fn()}
        t={t}
      />,
    );

    expect(screen.queryByRole("button", { name: "Reset to default" })).not.toBeInTheDocument();
  });
});

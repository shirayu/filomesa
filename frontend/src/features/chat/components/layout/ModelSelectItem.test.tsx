import { fireEvent, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import type { ModelResponse } from "@/types/api/types.gen";
import {
  trustedByteSize,
  trustedModelAnnotationKey,
  trustedModelMatchKey,
  trustedTokenCount,
  trustedWireModelId,
  type WireModelId,
} from "@/types/semantic-types.gen";
import { ModelSelectItem } from "./ModelSelectItem";

const model = (reasoning: ModelResponse["capabilities"] = {}): ModelResponse => ({
  id: trustedWireModelId("provider/model"),
  created: 0,
  object: "model",
  owned_by: "test",
  canonical_model_key: trustedModelAnnotationKey("mk1:model:aaaaaaaa"),
  model_match_key: trustedModelMatchKey("mm1:model"),
  capabilities: reasoning,
});

const baseProps = {
  modelPref: null,
  runningModels: new Set<WireModelId>(),
  t: (key: string) => key,
};

describe("ModelSelectItem capability indicators", () => {
  it("shows REASON when the model capability is supported", () => {
    render(
      <ModelSelectItem
        {...baseProps}
        display={{ capabilitySlotKeys: ["reasoning"] }}
        modelInfo={{ ...baseProps, model: model({ reasoning: "supported" }), capabilities: ["reasoning"] }}
      />,
    );

    expect(screen.getByRole("img", { name: "models.details.reasoning: models.details.supported" })).toBeInTheDocument();
  });

  it("aligns reasoning with the other capability indicators", () => {
    render(
      <ModelSelectItem
        {...baseProps}
        display={{ capabilitySlotKeys: ["image_input", "reasoning"] }}
        modelInfo={{
          ...baseProps,
          model: model({ image_input: "supported", reasoning: "supported" }),
          capabilities: ["image_input", "reasoning"],
        }}
      />,
    );

    const indicators = within(screen.getByTestId("model-capability-indicators")).getAllByRole("img");
    expect(indicators).toHaveLength(2);
    expect(indicators[1]).toHaveAccessibleName("models.details.reasoning: models.details.supported");
  });

  it("does not reserve unsupported capability slots in the compact layout", () => {
    render(
      <ModelSelectItem
        {...baseProps}
        display={{ capabilitySlotKeys: ["image_input", "reasoning"] }}
        modelInfo={{ ...baseProps, model: model({ reasoning: "supported" }), capabilities: ["reasoning"] }}
      />,
    );

    const indicators = screen.getByTestId("model-capability-indicators");
    expect(indicators).toHaveClass("flex", "md:grid");
    expect(indicators.children[0]).toHaveClass("max-md:hidden");
    expect(indicators.children[1]).not.toHaveClass("max-md:hidden");
  });
});

describe("ModelSelectItem resources and model names", () => {
  it("uses a compact mobile identity while keeping the full desktop display and title", () => {
    const compactModel = {
      ...model(),
      name: "Readable model name",
    };

    render(<ModelSelectItem {...baseProps} display={{}} modelInfo={{ ...baseProps, model: compactModel }} />);

    expect(screen.getByText("Readable model name")).toHaveClass(
      "break-words",
      "whitespace-normal",
      "text-sm",
      "md:hidden",
      "font-medium",
    );
    expect(screen.getByText(`${compactModel.name} (${compactModel.id})`)).toHaveClass("hidden", "md:block");
    expect(screen.getByTitle(`${compactModel.name} (${compactModel.id})`)).toBeInTheDocument();
  });

  it("emphasizes the selected model name on mobile", () => {
    const selectedModel = {
      ...model(),
      name: "Selected model name",
    };

    render(
      <ModelSelectItem
        {...baseProps}
        display={{ isSelected: true }}
        modelInfo={{ ...baseProps, model: selectedModel }}
      />,
    );

    expect(screen.getByText("Selected model name")).toHaveClass("font-semibold");
  });

  it("keeps unknown resource names accessible while hiding their compact meters", () => {
    render(<ModelSelectItem {...baseProps} display={{}} modelInfo={{ ...baseProps, model: model() }} />);

    const vram = screen.getByRole("img", { name: "chat.models.vram: chat.models.vramUnknown" });
    const contextWindow = screen.getByRole("img", {
      name: "chat.models.contextWindow: chat.models.contextWindowUnknown",
    });
    expect(vram).toHaveClass("max-md:sr-only");
    expect(contextWindow).toHaveClass("max-md:sr-only");
  });

  it("keeps known resources visible and exposes the complete model display as a title", () => {
    const knownModel = {
      ...model(),
      name: "A model with a display name that needs a compact layout title",
      estimated_vram_bytes: trustedByteSize(8 * 1024 * 1024 * 1024),
      context_window_tokens: trustedTokenCount(32_000),
    };

    render(<ModelSelectItem {...baseProps} display={{}} modelInfo={{ ...baseProps, model: knownModel }} />);

    expect(screen.getByRole("img", { name: "chat.models.vram: 8 GiB" })).not.toHaveClass("max-md:sr-only");
    expect(screen.getByRole("img", { name: "chat.models.contextWindow: 32K" })).not.toHaveClass("max-md:sr-only");
    expect(screen.getByTestId("model-resource-indicators")).toHaveClass("max-md:opacity-60");
    expect(screen.getByTitle(`${knownModel.name} (${knownModel.id})`)).toBeInTheDocument();
  });

  it("right-aligns compact metadata indicators", () => {
    const knownModel = {
      ...model(),
      estimated_vram_bytes: trustedByteSize(8 * 1024 * 1024 * 1024),
    };

    render(<ModelSelectItem {...baseProps} display={{}} modelInfo={{ ...baseProps, model: knownModel }} />);

    expect(screen.getByTestId("model-resource-indicators").parentElement).toHaveClass("justify-end");
  });
});

describe("ModelSelectItem model lock badge", () => {
  it("shows a lock badge when the model is locked, including when only the current tab holds the lease", () => {
    render(
      <ModelSelectItem
        {...baseProps}
        display={{}}
        modelInfo={{
          ...baseProps,
          model: { ...model(), supports_model_management: true },
          isModelLocked: true,
        }}
      />,
    );

    expect(screen.getByRole("img", { name: "chat.models.modelLocked" })).toBeInTheDocument();
  });

  it("does not show a lock badge when the model is not locked", () => {
    render(
      <ModelSelectItem
        {...baseProps}
        display={{}}
        modelInfo={{
          ...baseProps,
          model: { ...model(), supports_model_management: true },
          isModelLocked: false,
        }}
      />,
    );

    expect(screen.queryByRole("img", { name: "chat.models.modelLocked" })).not.toBeInTheDocument();
  });
});

describe("ModelSelectItem favorite control", () => {
  it("does not render favorite actions when the row has no annotation save handler", () => {
    render(<ModelSelectItem {...baseProps} display={{}} modelInfo={{ ...baseProps, model: model() }} />);

    expect(screen.queryByRole("button", { name: "chat.models.favoriteAdd" })).not.toBeInTheDocument();
  });

  it("adds a favorite with a separately labeled star button", () => {
    const onToggleFavorite = vi.fn();
    const onSelect = vi.fn();

    render(
      <ModelSelectItem
        {...baseProps}
        display={{}}
        modelInfo={{ ...baseProps, model: model(), modelPref: null }}
        onToggleFavorite={onToggleFavorite}
        onSelect={onSelect}
      />,
    );

    const favoriteButton = screen.getByRole("button", { name: "chat.models.favoriteAdd" });
    const favoriteSlot = screen.getByTestId("model-select-favorite-slot");
    expect(favoriteButton).toHaveAttribute("aria-pressed", "false");
    expect(favoriteButton).toHaveAttribute("title", "chat.models.favoriteAdd");
    expect(favoriteSlot.nextElementSibling?.tagName).toBe("BUTTON");

    fireEvent.click(favoriteButton);

    expect(onToggleFavorite).toHaveBeenCalledWith(true);
    expect(onSelect).not.toHaveBeenCalled();
    expect(favoriteButton).toHaveClass("size-8", "touch-target");
    expect(favoriteButton.querySelector("svg")).toHaveClass("group-hover:text-amber-500");
    expect(favoriteButton.querySelector("svg")).toHaveClass("group-focus-visible:text-amber-500");
  });

  it("removes a favorite and exposes the current pressed state", () => {
    const onToggleFavorite = vi.fn();

    render(
      <ModelSelectItem
        {...baseProps}
        display={{}}
        modelInfo={{ ...baseProps, model: model(), modelPref: { favorite: true } }}
        onToggleFavorite={onToggleFavorite}
      />,
    );

    const favoriteButton = screen.getByRole("button", { name: "chat.models.favoriteRemove" });
    expect(favoriteButton).toHaveAttribute("aria-pressed", "true");
    expect(favoriteButton.querySelector("svg")).toHaveClass("group-hover:text-amber-600");

    fireEvent.click(favoriteButton);

    expect(onToggleFavorite).toHaveBeenCalledWith(false);
  });

  it("supports keyboard activation", async () => {
    const user = userEvent.setup();
    const onToggleFavorite = vi.fn();

    render(
      <ModelSelectItem
        {...baseProps}
        display={{}}
        modelInfo={{ ...baseProps, model: model(), modelPref: null }}
        onToggleFavorite={onToggleFavorite}
      />,
    );

    const favoriteButton = screen.getByRole("button", { name: "chat.models.favoriteAdd" });
    favoriteButton.focus();
    await user.keyboard(" ");

    expect(onToggleFavorite).toHaveBeenCalledWith(true);
  });
});

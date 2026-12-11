import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { ModelCapabilityDisplay, ModelReasoningDisplay } from "./ModelCapabilityDisplay";

const t = (key: string): string => {
  const labels: Record<string, string> = {
    "chat.models.capability.image_input": "Image Input",
    "chat.models.capability.image_output": "Image Output",
    "chat.models.capability.direction.in": "IN",
    "chat.models.capability.direction.out": "OUT",
    "models.details.supported": "Supported",
    "models.details.unsupported": "Unsupported",
    "models.details.unknown": "Unknown",
    "models.details.reasoning": "Reasoning",
    "chat.models.reasoningShort": "REASON",
  };
  return labels[key] ?? key;
};

describe("ModelCapabilityDisplay", () => {
  it("uses the shared image icon and input color for supported input", () => {
    render(<ModelCapabilityDisplay capability="image_input" t={t} variant="option" />);

    expect(screen.getByRole("img", { name: "Image Input" })).toHaveClass("text-sky-700");
    expect(screen.getByText("IN")).toBeInTheDocument();
    expect(screen.getByText("Image Input")).toBeInTheDocument();
  });

  it("uses output color for supported output", () => {
    render(<ModelCapabilityDisplay capability="image_output" t={t} variant="option" />);

    expect(screen.getByRole("img", { name: "Image Output" })).toHaveClass("text-violet-700");
    expect(screen.getByText("OUT")).toBeInTheDocument();
  });

  it("mutes an inactive capability option", () => {
    render(<ModelCapabilityDisplay capability="image_input" active={false} t={t} variant="option" />);

    expect(screen.getByRole("img", { name: "Image Input" })).toHaveClass("text-muted-foreground");
  });

  it("shows a supported check only when the status mark is enabled", () => {
    render(<ModelCapabilityDisplay capability="image_input" showSupportedMark t={t} />);

    expect(screen.getByRole("img", { name: "Image Input: Supported" })).toHaveClass("max-md:opacity-60");
    expect(document.querySelector("svg.lucide-check")).toBeInTheDocument();
  });

  it.each([
    ["unsupported", "-"],
    ["unknown", "?"],
  ] as const)("marks %s without using the supported direction color", (support, mark) => {
    render(<ModelCapabilityDisplay capability="image_input" support={support} t={t} variant="detail" />);

    expect(screen.getByText(mark)).toBeInTheDocument();
    expect(screen.getByText(support === "unsupported" ? "Unsupported" : "Unknown")).toBeInTheDocument();
  });

  it("uses the same compact icon-and-label shape for reasoning", () => {
    render(<ModelReasoningDisplay support="supported" t={t} display={{ variant: "option" }} />);

    expect(screen.getByText("REASON")).toBeInTheDocument();
    expect(screen.getByRole("img", { name: "Reasoning" })).toBeInTheDocument();
  });

  it("uses the shared support indicator for reasoning", () => {
    render(
      <ModelReasoningDisplay support="supported" t={t} display={{ showSupportedMark: true, variant: "compact" }} />,
    );

    expect(screen.getByText("REASON")).toBeInTheDocument();
    expect(document.querySelector("svg.lucide-check")).toBeInTheDocument();
    expect(screen.getByRole("img", { name: "Reasoning: Supported" })).toBeInTheDocument();
  });

  it("shows unsupported reasoning without a mode value", () => {
    render(<ModelReasoningDisplay support="unsupported" t={t} display={{ variant: "compact" }} />);

    const indicator = screen.getByRole("img", { name: "Reasoning: Unsupported" });
    expect(screen.getByText("REASON")).toBeInTheDocument();
    expect(screen.getByText("-")).toBeInTheDocument();
    expect(indicator).toHaveClass("bg-muted/50", "text-muted-foreground");
  });
});

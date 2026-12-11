import { render, screen, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import type { ModelResponse } from "@/types/api/types.gen";
import { trustedModelAnnotationKey, trustedModelMatchKey, trustedWireModelId } from "@/types/semantic-types.gen";
import { ModelSelectItem } from "./ModelSelectItem";
import { ModelStartupElapsedTimer, ModelStatusGlyph } from "./ModelStartupStatus";

const elapsed = vi.hoisted((): { current: number | null } => ({ current: null }));
vi.mock("@/hooks/resources/useRunningModels", () => ({ useLoadingElapsedMs: () => elapsed.current }));

const t = (key: string) => key;

const model: ModelResponse = {
  id: trustedWireModelId("m1"),
  name: "M1",
  created: 0,
  object: "model",
  owned_by: "test",
  canonical_model_key: trustedModelAnnotationKey("mk1:m1:aaaaaaaa"),
  model_match_key: trustedModelMatchKey("mm1:m1"),
  supports_model_management: true,
};

describe("ModelStartupElapsedTimer", () => {
  it("shows elapsed time and announces startup status without numeric updates", () => {
    elapsed.current = 7000;
    render(
      <ModelStartupElapsedTimer
        modelId={trustedWireModelId("m1")}
        startup={{ progressFraction: 0.5, message: "warming" }}
        t={(key, options) => (options?.time ? `${key} ${options.time}` : key)}
      />,
    );
    expect(screen.getByTestId("model-startup-elapsed")).toHaveTextContent("00:07");
    expect(screen.getByRole("status")).toHaveTextContent("chat.models.statusStarting: warming");
    expect(screen.getByRole("status").textContent).not.toMatch(/\d/);
    expect(screen.queryByRole("progressbar")).not.toBeInTheDocument();
    expect(screen.queryByText("warming")).not.toBeInTheDocument();
    expect(
      screen.queryByText("chat.models.statusStarting", { selector: "span:not(.sr-only)" }),
    ).not.toBeInTheDocument();
  });

  it("omits the time when the provider has no anchor", () => {
    elapsed.current = null;
    render(
      <ModelStartupElapsedTimer
        modelId={trustedWireModelId("m1")}
        startup={{ progressFraction: null, message: null }}
        t={t}
      />,
    );
    expect(screen.queryByTestId("model-startup-elapsed")).not.toBeInTheDocument();
  });
});

describe("ModelStatusGlyph", () => {
  it.each([
    ["starting", "chat.models.statusStarting"],
    ["running", "chat.models.statusRunning"],
    ["paused", "chat.models.statusPaused"],
    ["stopped", "chat.models.statusStopped"],
  ] as const)("names the %s state", (state, name) => {
    render(<ModelStatusGlyph state={state} t={t} />);
    expect(screen.getByRole("img", { name })).toBeInTheDocument();
  });
});

describe("ModelSelectItem paused status", () => {
  const renderItem = (isPaused: boolean, running: boolean) =>
    render(
      <ModelSelectItem
        modelInfo={{ model, modelPref: null, runningModels: new Set(running ? [model.id] : []), isPaused }}
        t={t}
      />,
    );

  it("shows paused instead of stopped or running when upstream inference is paused", () => {
    renderItem(true, false);
    expect(screen.getByTestId("model-status-paused")).toBeInTheDocument();
    expect(screen.queryByTestId("model-status-stopped")).not.toBeInTheDocument();
  });

  it("returns to the normal status once the pause is gone", () => {
    renderItem(false, true);
    expect(screen.getByTestId("model-status-running")).toBeInTheDocument();
    expect(screen.queryByTestId("model-status-paused")).not.toBeInTheDocument();
  });
});

describe("ModelSelectItem startup row", () => {
  const renderItem = (startup: { progressFraction: number | null; message: string | null } | null, running = false) =>
    render(
      <ModelSelectItem
        modelInfo={{
          model,
          modelPref: null,
          runningModels: new Set(running ? [model.id] : []),
          startup,
        }}
        t={t}
      />,
    );

  it("shows a spinner glyph, label, and percentage but not the message", () => {
    renderItem({ progressFraction: 0.375, message: "a very long upstream message" });
    const row = screen.getByTestId("model-startup-row");
    expect(within(row).getByText("chat.models.statusStarting")).toBeInTheDocument();
    expect(within(row).getByText("38%")).toBeInTheDocument();
    expect(screen.queryByText("a very long upstream message")).not.toBeInTheDocument();
    expect(screen.getByRole("img", { name: "chat.models.statusStarting" })).toBeInTheDocument();
  });

  it("omits the percentage for unknown progress", () => {
    renderItem({ progressFraction: null, message: null });
    expect(screen.getByTestId("model-startup-row")).not.toHaveTextContent("%");
  });

  it("renders no startup slot and the running or stopped glyph otherwise", () => {
    const { unmount } = renderItem(null, true);
    expect(screen.queryByTestId("model-startup-row")).not.toBeInTheDocument();
    expect(screen.getByRole("img", { name: "chat.models.statusRunning" })).toBeInTheDocument();
    unmount();
    renderItem(null, false);
    expect(screen.getByRole("img", { name: "chat.models.statusStopped" })).toBeInTheDocument();
  });
});

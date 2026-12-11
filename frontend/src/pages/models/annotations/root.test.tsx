import type { ReactNode } from "react";
import { describe, expect, it, vi } from "vitest";
import { render, screen } from "@/test/utils/test-utils";
import type { ModelAnnotationKey } from "@/types/semantic-types.gen";
import { ModelCopyAnnotationsPage } from "./root";

const mocks = vi.hoisted(() => ({
  searchParams: new URLSearchParams(),
}));

vi.mock("react-i18next", async (importOriginal) => {
  const actual = await importOriginal<typeof import("react-i18next")>();
  return {
    ...actual,
    useTranslation: () => ({ t: (key: string) => key }),
  };
});

vi.mock("react-router", async (importOriginal) => {
  const actual = await importOriginal<typeof import("react-router")>();
  return {
    ...actual,
    useSearchParams: () => [mocks.searchParams, vi.fn()],
  };
});

vi.mock("@/hooks/usePageTitle", () => ({ usePageTitle: vi.fn() }));

vi.mock("@/features/models/components/ModelManagementPageTemplate", () => ({
  ModelManagementPageTemplate: ({ activeTab, children }: { activeTab: string; children: ReactNode }) => (
    <section data-active-tab={activeTab}>{children}</section>
  ),
}));

vi.mock("@/features/models/components/ModelTransferPanelContainer", () => ({
  ModelTransferPanelContainerContent: ({
    mode,
    initialSourceKey,
    initialTargetKey,
  }: {
    mode: string;
    initialSourceKey: ModelAnnotationKey | null;
    initialTargetKey: ModelAnnotationKey | null;
  }) => (
    <div
      data-testid="transfer-panel"
      data-mode={mode}
      data-source={initialSourceKey ?? ""}
      data-target={initialTargetKey ?? ""}
    />
  ),
}));

describe("ModelCopyAnnotationsPage", () => {
  it("passes parsed source and target query parameters into the transfer panel", () => {
    mocks.searchParams = new URLSearchParams({
      source: "mk1:source:aaaaaaaaaaaa",
      target: "mk1:target:bbbbbbbbbbbb",
    });

    render(<ModelCopyAnnotationsPage />);

    const page = screen.getByTestId("transfer-panel").parentElement;
    expect(page).toHaveAttribute("data-active-tab", "annotations");
    expect(screen.getByTestId("transfer-panel")).toHaveAttribute("data-mode", "copy");
    expect(screen.getByTestId("transfer-panel")).toHaveAttribute("data-source", "mk1:source:aaaaaaaaaaaa");
    expect(screen.getByTestId("transfer-panel")).toHaveAttribute("data-target", "mk1:target:bbbbbbbbbbbb");
  });

  it("passes null initial keys when the URL does not carry copy parameters", () => {
    mocks.searchParams = new URLSearchParams();

    render(<ModelCopyAnnotationsPage />);

    expect(screen.getByTestId("transfer-panel")).toHaveAttribute("data-source", "");
    expect(screen.getByTestId("transfer-panel")).toHaveAttribute("data-target", "");
  });
});

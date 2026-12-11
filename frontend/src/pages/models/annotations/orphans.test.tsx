import type { ReactNode } from "react";
import { describe, expect, it, vi } from "vitest";
import { ROUTES } from "@/constants/routes.gen";
import { buildModelAnnotationKey } from "@/test/utils/semantic-type-builders";
import { render, screen } from "@/test/utils/test-utils";
import type { ModelAnnotationKey } from "@/types/semantic-types.gen";
import { ModelOrphansAnnotationsPage } from "./orphans";

const mocks = vi.hoisted(() => ({
  navigate: vi.fn(),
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
    useNavigate: () => mocks.navigate,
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
    onCopyAnnotationsRequest,
  }: {
    mode: string;
    onCopyAnnotationsRequest: (source: ModelAnnotationKey, target?: ModelAnnotationKey) => void;
  }) => (
    <div data-testid="transfer-panel" data-mode={mode}>
      <button
        type="button"
        onClick={() => onCopyAnnotationsRequest(buildModelAnnotationKey("mk1:source:aaaaaaaaaaaa"))}
      >
        copy source
      </button>
      <button
        type="button"
        onClick={() =>
          onCopyAnnotationsRequest(
            buildModelAnnotationKey("mk1:source:aaaaaaaaaaaa"),
            buildModelAnnotationKey("mk1:target:bbbbbbbbbbbb"),
          )
        }
      >
        copy source to target
      </button>
    </div>
  ),
}));

describe("ModelOrphansAnnotationsPage", () => {
  it("renders the orphan annotations transfer mode in the annotations tab", () => {
    render(<ModelOrphansAnnotationsPage />);

    const page = screen.getByTestId("transfer-panel").parentElement;
    expect(page).toHaveAttribute("data-active-tab", "annotations/orphans");
    expect(screen.getByTestId("transfer-panel")).toHaveAttribute("data-mode", "orphans");
  });

  it("navigates to copy annotations with the selected source", () => {
    render(<ModelOrphansAnnotationsPage />);

    screen.getByRole("button", { name: "copy source" }).click();

    expect(mocks.navigate).toHaveBeenCalledWith(`${ROUTES.MODELS_ANNOTATIONS_ROOT}?source=mk1%3Asource%3Aaaaaaaaaaaaa`);
  });

  it("navigates to copy annotations with selected source and target", () => {
    render(<ModelOrphansAnnotationsPage />);

    screen.getByRole("button", { name: "copy source to target" }).click();

    expect(mocks.navigate).toHaveBeenCalledWith(
      `${ROUTES.MODELS_ANNOTATIONS_ROOT}?source=mk1%3Asource%3Aaaaaaaaaaaaa&target=mk1%3Atarget%3Abbbbbbbbbbbb`,
    );
  });
});

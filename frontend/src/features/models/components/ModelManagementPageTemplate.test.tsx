import { screen } from "@testing-library/react";
import type { ReactNode } from "react";
import { describe, expect, it, vi } from "vitest";
import { render } from "@/test/utils/test-utils";
import { ModelManagementPageTemplate } from "./ModelManagementPageTemplate";

vi.mock("../hooks/useModelCatalog", () => ({
  ModelCatalogProvider: ({ children }: { children: ReactNode }) => <>{children}</>,
  useModelCatalog: () => ({
    viewModel: {
      items: [
        {
          canonicalModelKey: "mk1:old:aaaaaaaaaaaa",
          modelMatchKey: "mm1:old",
          displayName: "Old Model",
          available: false,
          annotation: { notes: "saved" },
          labels: [],
          providerAppearances: [],
          providerNames: [],
          source: {},
        },
        {
          canonicalModelKey: "mk1:new:bbbbbbbbbbbb",
          modelMatchKey: "mm1:new",
          displayName: "New Model",
          available: true,
          annotation: null,
          labels: [],
          providerAppearances: [],
          providerNames: [],
          source: {},
        },
      ],
    },
  }),
}));

describe("ModelManagementPageTemplate", () => {
  it("renders URL-backed tabs and chat return link", () => {
    render(
      <ModelManagementPageTemplate activeTab="annotations/orphans">
        <div>Annotations body</div>
      </ModelManagementPageTemplate>,
    );

    expect(screen.getByRole("heading", { name: "Models" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Back to chat" })).toHaveAttribute("href", "/chat");
    expect(screen.getByRole("tab", { name: "Models" })).toHaveAttribute("href", "/models");
    expect(screen.getByRole("tab", { name: "Labels" })).toHaveAttribute("href", "/models/labels");
    expect(screen.getByRole("tab", { name: "Label Groups" })).toHaveAttribute("href", "/models/label-groups");
    expect(screen.getByRole("tab", { name: "Copy annotations" })).toHaveAttribute("href", "/models/annotations");
    expect(screen.getByRole("tab", { name: "Orphaned annotations 1" })).toHaveAttribute(
      "href",
      "/models/annotations/orphans",
    );
    expect(screen.getByRole("tab", { name: "Orphaned annotations 1" })).toHaveAttribute("aria-selected", "true");
    expect(screen.getByText("Annotations body")).toBeInTheDocument();
  });

  it("marks the Label Groups tab as selected on its route", () => {
    render(
      <ModelManagementPageTemplate activeTab="label-groups">
        <div>Label groups body</div>
      </ModelManagementPageTemplate>,
    );

    expect(screen.getByRole("tab", { name: "Label Groups" })).toHaveAttribute("aria-selected", "true");
    expect(screen.getByRole("tab", { name: "Labels" })).toHaveAttribute("aria-selected", "false");
  });
});

import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { describe, expect, it, vi } from "vitest";
import { ModelCatalogStatus, type ModelCatalogStatusProps } from "./ModelCatalogStatus";

const t = (key: string) => key;

const baseProps: ModelCatalogStatusProps = {
  hasReceivedData: true,
  hasModels: true,
  queryError: null,
  availability: "available",
  onRefresh: vi.fn(),
  t,
};

const renderStatus = (props: Partial<ModelCatalogStatusProps>) =>
  render(
    <MemoryRouter>
      <ModelCatalogStatus {...baseProps} {...props} />
    </MemoryRouter>,
  );

describe("ModelCatalogStatus", () => {
  it("renders nothing for a fresh available catalog with models", () => {
    renderStatus({ availability: "available", hasModels: true });
    expect(screen.queryByTestId("model-catalog-status")).not.toBeInTheDocument();
  });

  it("shows the partial-failure warning with a refresh action when models remain", () => {
    renderStatus({ availability: "partial-failure", hasModels: true });
    expect(screen.getByText("chat.models.catalog.partialFailure")).toBeInTheDocument();
    expect(screen.getByTestId("model-catalog-refresh")).toBeInTheDocument();
  });

  it("shows the same partial-failure warning when the models list is empty", () => {
    renderStatus({ availability: "partial-failure", hasModels: false });
    expect(screen.getByText("chat.models.catalog.partialFailure")).toBeInTheDocument();
    expect(screen.queryByText("chat.models.catalog.noActiveProviderTitle")).not.toBeInTheDocument();
  });

  it("shows the initial HTTP error state with a refresh action when no data has ever loaded", () => {
    renderStatus({ hasReceivedData: false, queryError: new Error("network down") });
    expect(screen.getByText("chat.models.catalog.loadError")).toBeInTheDocument();
    expect(screen.getByTestId("model-catalog-refresh")).toBeInTheDocument();
  });

  it("renders nothing while loading (no data, no error)", () => {
    renderStatus({ hasReceivedData: false, queryError: null });
    expect(screen.queryByTestId("model-catalog-status")).not.toBeInTheDocument();
  });

  it("shows a stale non-blocking warning alongside existing models on a refetch error", () => {
    renderStatus({ hasReceivedData: true, hasModels: true, availability: "available", queryError: new Error("boom") });
    expect(screen.getByTestId("model-catalog-stale-warning")).toBeInTheDocument();
    expect(screen.getByTestId("model-catalog-refresh")).toBeInTheDocument();
  });

  it("layers the stale warning on top of the partial-failure warning together", () => {
    renderStatus({
      hasReceivedData: true,
      hasModels: true,
      availability: "partial-failure",
      queryError: new Error("boom"),
    });
    expect(screen.getByText("chat.models.catalog.partialFailure")).toBeInTheDocument();
    expect(screen.getByTestId("model-catalog-stale-warning")).toBeInTheDocument();
  });

  it("shows the unknown message while availability has not been fetched and there are no models", () => {
    renderStatus({ availability: null, hasModels: false });
    expect(screen.getByText("chat.models.catalog.unknown")).toBeInTheDocument();
    expect(screen.queryByText("chat.models.catalog.noActiveProviderTitle")).not.toBeInTheDocument();
  });

  it("shows the admin CTA for no-active-provider when canConfigureProviders is true", () => {
    renderStatus({ availability: "no-active-provider", hasModels: false, canConfigureProviders: true });
    expect(screen.getByText("chat.models.catalog.noActiveProviderTitle")).toBeInTheDocument();
    expect(screen.getByText("chat.models.catalog.noActiveProviderDescription")).toBeInTheDocument();
    const emptyState = screen.getByTestId("model-catalog-empty-state");
    expect(emptyState.firstElementChild).toHaveClass("border-amber-300/70", "bg-amber-50");
    const cta = screen.getByTestId("model-catalog-admin-cta");
    expect(cta).toHaveAttribute("href", "/admin/providers");
    expect(screen.queryByTestId("model-catalog-ask-admin")).not.toBeInTheDocument();
  });

  it("shows an ask-an-administrator message instead of a link for non-admins", () => {
    renderStatus({ availability: "no-active-provider", hasModels: false, canConfigureProviders: false });
    expect(screen.getByTestId("model-catalog-ask-admin")).toBeInTheDocument();
    expect(screen.queryByTestId("model-catalog-admin-cta")).not.toBeInTheDocument();
  });

  it("shows the no-models message distinctly from no-active-provider", () => {
    renderStatus({ availability: "no-models", hasModels: false, canConfigureProviders: true });
    expect(screen.getByText("chat.models.catalog.noModels")).toBeInTheDocument();
    expect(screen.queryByText("chat.models.catalog.noActiveProviderTitle")).not.toBeInTheDocument();
  });

  it("does not expose a Provider CTA when an explicit empty state is stale", () => {
    renderStatus({
      availability: "no-active-provider",
      hasModels: false,
      canConfigureProviders: true,
      queryError: new Error("refetch failed"),
    });
    expect(screen.getByTestId("model-catalog-stale-warning")).toBeInTheDocument();
    expect(screen.getByTestId("model-catalog-refresh")).toBeInTheDocument();
    expect(screen.queryByTestId("model-catalog-admin-cta")).not.toBeInTheDocument();
  });
});

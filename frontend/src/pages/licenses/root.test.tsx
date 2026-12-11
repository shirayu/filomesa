import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { afterEach, describe, expect, it, vi } from "vitest";
import "@/lib/i18n";
import { LicensesPage } from "./root";

const inventory = {
  schema_version: 1,
  entries: [
    {
      ecosystem: "npm",
      name: "vite",
      version: "8.4.1",
      license: "MIT",
      license_text_sha256: "a".repeat(64),
      reference_url: "https://example.com/vite",
      license_text_source: "package notice",
      origins: ["normal-ui"],
      frontend_bundles: ["normal-ui"],
    },
    {
      ecosystem: "python",
      name: "hidden-kit",
      version: "1.2.3",
      license: "BSD-3-Clause",
      license_text_sha256: "b".repeat(64),
      reference_url: null,
      license_text_source: "package notice",
      origins: ["python-runtime"],
      frontend_bundles: [],
    },
  ],
  license_texts: {
    ["a".repeat(64)]: "MIT license text for Vite.",
    ["b".repeat(64)]: "BSD license text for hidden-kit.",
  },
};

const renderPage = () =>
  render(
    <MemoryRouter initialEntries={["/licenses"]}>
      <LicensesPage />
    </MemoryRouter>,
  );

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe("LicensesPage", () => {
  it("opens package metadata and license text from the software name", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue({ ok: true, json: async () => inventory }));
    const user = userEvent.setup();
    renderPage();

    await user.click(await screen.findByRole("button", { name: "vite" }));
    const details = screen.getByRole("dialog", { name: "vite" });
    expect(within(details).getByText("8.4.1")).toBeInTheDocument();
    expect(within(details).getByText("MIT", { exact: true })).toBeInTheDocument();
    expect(within(details).getByText("MIT license text for Vite.")).toBeVisible();
  });

  it("filters by package fields and dependency type", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue({ ok: true, json: async () => inventory }));
    renderPage();
    await screen.findByText("hidden-kit");

    fireEvent.change(screen.getByRole("searchbox", { name: "Search dependencies" }), { target: { value: "vite" } });
    expect(screen.getByText("vite")).toBeInTheDocument();
    expect(screen.queryByText("hidden-kit")).not.toBeInTheDocument();

    fireEvent.change(screen.getByRole("searchbox", { name: "Search dependencies" }), { target: { value: "" } });
    fireEvent.change(screen.getByRole("combobox", { name: "Dependency type" }), { target: { value: "python" } });
    expect(screen.getByText("hidden-kit")).toBeInTheDocument();
    expect(screen.queryByText("vite")).not.toBeInTheDocument();
  });

  it("shows an error instead of an empty list when the artifact schema is invalid", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({ ok: true, json: async () => ({ schema_version: 2, entries: [] }) }),
    );
    renderPage();

    expect(await screen.findByRole("alert")).toHaveTextContent("License information could not be displayed");
    expect(screen.queryByText("No packages match these filters.")).not.toBeInTheDocument();
  });

  it("shows an error when the artifact cannot be read", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new Error("offline")));
    renderPage();

    expect(await screen.findByRole("alert")).toHaveTextContent("License information could not be displayed");
  });

  it("shows the application license and a genuine empty inventory state", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({
        ok: true,
        json: async () => ({ schema_version: 1, entries: [], license_texts: {} }),
      }),
    );
    renderPage();

    expect(screen.getByText("AGPL-3.0-only")).toBeInTheDocument();
    expect(await screen.findByText("No packages match these filters.")).toBeInTheDocument();
  });
});

import { screen, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { render } from "@/test/utils/test-utils";
import type { StatusResponse, VersionInfoResponse } from "@/types/api/types.gen";
import { AdminSystemInfoPage } from "./system-info";

const { getStatus, getVersionInfo } = vi.hoisted(() => ({ getStatus: vi.fn(), getVersionInfo: vi.fn() }));

vi.mock("@/types/api/sdk.gen", () => ({
  getStatusApiStatusGet: getStatus,
  getVersionInfoApiAdminVersionInfoGet: getVersionInfo,
}));

const status: StatusResponse = {
  status: "unhealthy",
  database: { connected: true, health: "ok" },
  storage: { connected: false, health: "error" },
  timestamp: "2026-10-06T00:00:00Z",
};

const versionInfo: VersionInfoResponse = {
  build: { application_version: "1.2.3", source_revision: "abc123def456" },
  release_update: {
    status: "update_available",
    current_version: "1.2.3",
    latest_stable_version: "1.3.0",
    release_url: "https://github.com/shirayu/filomesa/releases/tag/v1.3.0",
  },
  internal: { runtime_contract_version: 1, workflow_schema_version: 4 },
  portable: { chat_export_format_versions: ["4.0", "5.0"], user_settings_export_schema_version: 3 },
  external: { llama_swap_minimum_supported_version: "v999" },
  database: {
    availability: "available",
    engine_version: "16.4",
    migration: { status: "known_older", expected_head: "head_c", current_revisions: ["head_b"] },
  },
};

const sectionOf = (name: string) => {
  const section = screen.getByRole("heading", { name }).closest("section");
  if (!section) throw new Error(`No section for heading ${name}`);
  return section;
};

describe("AdminSystemInfoPage", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    getStatus.mockResolvedValue({ data: status });
    getVersionInfo.mockResolvedValue({ data: versionInfo });
  });

  it("shows operational status with storage as bucket reachability", async () => {
    render(<AdminSystemInfoPage />);

    expect(await screen.findByText("Database Connection")).toBeInTheDocument();
    expect(screen.getByText("Storage Bucket Reachability")).toBeInTheDocument();
    expect(screen.getByText("Unreachable")).toBeInTheDocument();
    expect(screen.getByText("Unhealthy")).toBeInTheDocument();
    expect(screen.queryByText("Storage Health")).not.toBeInTheDocument();
    expect(screen.queryByText("Database Health")).not.toBeInTheDocument();
  });

  it("shows build, compatibility and database revision values once", async () => {
    render(<AdminSystemInfoPage />);

    expect(await screen.findByText("1.2.3")).toBeInTheDocument();
    expect(screen.getByText("Workflow schema").nextElementSibling).toHaveTextContent("4");
    expect(screen.getByText("4.0, 5.0")).toBeInTheDocument();
    expect(screen.getByText("Database engine version").nextElementSibling).toHaveTextContent("16.4");
    expect(screen.getByText("Applied schema revisions").nextElementSibling).toHaveTextContent("head_b");
    expect(screen.getByText("Expected schema head").nextElementSibling).toHaveTextContent("head_c");
    expect(screen.getByText("Schema status").nextElementSibling).toHaveTextContent("Older than expected");
    expect(screen.getAllByText("head_c")).toHaveLength(1);
  });

  it("shows an unavailable database section without hiding other version information", async () => {
    getVersionInfo.mockResolvedValue({
      data: { ...versionInfo, database: { availability: "unavailable", engine_version: null, migration: null } },
    });
    render(<AdminSystemInfoPage />);

    expect(await screen.findByText("Database version information could not be read.")).toBeInTheDocument();
    expect(screen.getByText("1.2.3")).toBeInTheDocument();
    expect(screen.queryByText("Schema status")).not.toBeInTheDocument();
    expect(screen.queryByText("Current")).not.toBeInTheDocument();
  });

  it("shows the release update link", async () => {
    render(<AdminSystemInfoPage />);

    expect(await screen.findByText("Stable release 1.3.0 is available.")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "View release" })).toHaveAttribute(
      "href",
      "https://github.com/shirayu/filomesa/releases/tag/v1.3.0",
    );
  });

  it("does not claim up to date when the release check is unavailable", async () => {
    getVersionInfo.mockResolvedValue({
      data: {
        ...versionInfo,
        release_update: {
          status: "unavailable",
          current_version: "1.2.3",
          latest_stable_version: null,
          release_url: null,
        },
      },
    });
    render(<AdminSystemInfoPage />);

    expect(await screen.findByText("The latest stable release could not be checked.")).toBeInTheDocument();
    expect(screen.queryByText("This installation is using the latest stable release.")).not.toBeInTheDocument();
    expect(screen.getByText("Database Connection")).toBeInTheDocument();
  });

  it("keeps version sections visible when only the status request fails", async () => {
    getStatus.mockRejectedValue(new Error("request failed"));
    render(<AdminSystemInfoPage />);

    expect(await screen.findByText("Failed to fetch system status")).toBeInTheDocument();
    expect(await screen.findByText("1.2.3")).toBeInTheDocument();
    expect(screen.getByText("Stable release 1.3.0 is available.")).toBeInTheDocument();
  });

  it("keeps the status section visible when only the version request fails", async () => {
    getVersionInfo.mockRejectedValue(new Error("request failed"));
    render(<AdminSystemInfoPage />);

    expect(await screen.findByText("Database Connection")).toBeInTheDocument();
    const alerts = await screen.findAllByText("Failed to fetch version information");
    expect(alerts.length).toBe(2);
    expect(within(sectionOf("Operational status")).queryByRole("alert")).not.toBeInTheDocument();
  });
});

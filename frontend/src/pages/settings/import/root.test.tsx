import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { render } from "@/test/utils/test-utils";
import { SettingsImportPage } from "./root";

const { mockImportFromFileContent, mockUseSettingImport } = vi.hoisted(() => ({
  mockImportFromFileContent: vi.fn(),
  mockUseSettingImport: vi.fn(),
}));

vi.mock("react-i18next", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-i18next")>()),
  useTranslation: () => ({
    t: (key: string, options?: Record<string, unknown>) => (options ? `${key}:${JSON.stringify(options)}` : key),
  }),
}));
vi.mock("@/hooks/usePageTitle", () => ({ usePageTitle: vi.fn() }));
vi.mock("@/features/settings/user/importExport/useSettingImport", () => ({
  useSettingImport: () => mockUseSettingImport(),
}));

const getFileInput = (): HTMLInputElement => screen.getByTestId<HTMLInputElement>("setting-import-file-input");

describe("SettingsImportPage", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mockUseSettingImport.mockReturnValue({
      isImporting: false,
      outcome: null,
      importFromFileContent: mockImportFromFileContent,
    });
  });

  it("opens the hidden file input when the import button is clicked", async () => {
    const user = userEvent.setup();
    render(<SettingsImportPage />);

    const input = getFileInput();
    const click = vi.spyOn(input, "click").mockImplementation(() => {});

    await user.click(screen.getByTestId("setting-import-trigger"));

    expect(click).toHaveBeenCalledOnce();
  });

  it("reads the selected file and forwards its content", async () => {
    const user = userEvent.setup();
    render(<SettingsImportPage />);

    const file = new File(['{"schema_version":1}'], "export.json", { type: "application/json" });
    await user.upload(getFileInput(), file);

    await vi.waitFor(() => {
      expect(mockImportFromFileContent).toHaveBeenCalledWith('{"schema_version":1}');
    });
  });

  it("shows a validation error message without a region breakdown", () => {
    mockUseSettingImport.mockReturnValue({
      isImporting: false,
      outcome: { kind: "validationError", message: "bad file" },
      importFromFileContent: mockImportFromFileContent,
    });

    render(<SettingsImportPage />);

    expect(screen.getByText("bad file")).toBeInTheDocument();
    expect(screen.queryByTestId("setting-import-result")).not.toBeInTheDocument();
  });

  const ALL_REGIONS = [
    "display",
    "chat",
    "attachments",
    "notifications",
    "mediaCleanup",
    "modelRuntime",
    "modelLibrary",
  ] as const;

  it("shows every region as applied on full success", () => {
    mockUseSettingImport.mockReturnValue({
      isImporting: false,
      outcome: {
        kind: "applied",
        summary: {
          results: ALL_REGIONS.map((region) => ({ region, status: "success" as const })),
          succeededRegions: [...ALL_REGIONS],
          failedRegions: [],
        },
      },
      importFromFileContent: mockImportFromFileContent,
    });

    render(<SettingsImportPage />);

    const result = screen.getByTestId("setting-import-result");
    for (const region of ALL_REGIONS) {
      expect(result).toHaveTextContent(`userSettings.exportImport.import.regions.${region}`);
    }
    expect(result).not.toHaveTextContent("userSettings.exportImport.import.results.regionFailed");
    expect(result).not.toHaveTextContent("userSettings.exportImport.import.messages.partialFailure");
  });

  it("lists every region's status and shows the failure reason when some regions fail", () => {
    mockUseSettingImport.mockReturnValue({
      isImporting: false,
      outcome: {
        kind: "applied",
        summary: {
          results: [
            { region: "display", status: "success" },
            { region: "chat", status: "success" },
            { region: "attachments", status: "failure", error: new Error("network error") },
            { region: "notifications", status: "success" },
            { region: "mediaCleanup", status: "success" },
            { region: "modelRuntime", status: "success" },
            { region: "modelLibrary", status: "success" },
          ],
          succeededRegions: ["display", "chat", "notifications", "mediaCleanup", "modelRuntime", "modelLibrary"],
          failedRegions: ["attachments"],
        },
      },
      importFromFileContent: mockImportFromFileContent,
    });

    render(<SettingsImportPage />);

    const result = screen.getByTestId("setting-import-result");
    expect(result).toHaveTextContent("userSettings.exportImport.import.results.failed");
    for (const region of ALL_REGIONS) {
      expect(result).toHaveTextContent(`userSettings.exportImport.import.regions.${region}`);
    }
    expect(result).toHaveTextContent("network error");
  });
});

import { describe, expect, it } from "vitest";
import { settingImportRegionLabel } from "./regionLabels";
import { SETTING_IMPORT_REGIONS } from "./regionMapping";

describe("settingImportRegionLabel", () => {
  it("resolves an i18n key for every region", () => {
    const t = (key: string) => key;
    for (const region of SETTING_IMPORT_REGIONS) {
      expect(settingImportRegionLabel(region, t)).toBe(`userSettings.exportImport.import.regions.${region}`);
    }
  });
});

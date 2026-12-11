import fs from "node:fs";
import path from "node:path";
import { afterEach, describe, expect, it } from "vitest";
import { runCheck } from "./check-page-template";
import { cleanupTempPageTemplateProjects, createTempPageTemplateProject } from "./check-page-template-test-utils";

describe("check-page-template layout primitives", () => {
  afterEach(() => {
    cleanupTempPageTemplateProjects();
  });

  it("fails when a page imports PageContainer directly", async () => {
    const { dir, pagesDir } = createTempPageTemplateProject();
    fs.writeFileSync(
      path.join(pagesDir, "media.tsx"),
      `
import { PageContainer } from "@/components/layout/PageContainer";

export const MediaPage = () => {
  return <PageContainer>Media</PageContainer>;
};
      `,
      "utf8",
    );

    const issues = await runCheck(dir);

    expect(issues).toHaveLength(1);
    expect(issues[0]?.message).toContain("instead of PageContainer directly");
  });
});

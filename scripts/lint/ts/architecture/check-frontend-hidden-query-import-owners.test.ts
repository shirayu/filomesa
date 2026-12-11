import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { afterEach, describe, expect, it } from "vitest";
import { runCheck } from "./check-frontend-hidden-query";

const temporaryDirectories: string[] = [];

const createProject = (files: Record<string, string>) => {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), "frontend-hidden-query-import-owners-"));
  for (const [relativePath, source] of Object.entries(files)) {
    const filePath = path.join(root, relativePath);
    fs.mkdirSync(path.dirname(filePath), { recursive: true });
    fs.writeFileSync(filePath, source, "utf8");
  }
  temporaryDirectories.push(root);
  return root;
};

const queryHook = `
import { useApiQuery } from "@/hooks/api/useApiQuery";
export const useWorkflowPresets = () => useApiQuery({});
`;

const ownerComponent = `
import { useWorkflowPresets } from "@/hooks/api/useWorkflowPresets";
export const WorkflowPresetList = () => {
  const result = useWorkflowPresets();
  return <div>{result.data}</div>;
};
`;

describe("check-frontend-hidden-query import owners", () => {
  afterEach(() => {
    for (const directory of temporaryDirectories) fs.rmSync(directory, { recursive: true, force: true });
    temporaryDirectories.length = 0;
  });

  it.each([
    ["export { WorkflowPresetList } from './WorkflowPresetList';", "WorkflowPresetList", "WorkflowPresetList"],
    [
      "export { WorkflowPresetList as ExportedWorkflowPresetList } from './WorkflowPresetList';",
      "ExportedWorkflowPresetList as PresetList",
      "PresetList",
    ],
    ["export * from './WorkflowPresetList';", "WorkflowPresetList", "WorkflowPresetList"],
  ])(
    "flags query-owner child components exported through one-hop barrels: %s",
    (barrelExport, importClause, mountedName) => {
      const root = createProject({
        "frontend/src/hooks/api/useWorkflowPresets.ts": queryHook,
        "frontend/src/features/chat/WorkflowPresetList.tsx": ownerComponent,
        "frontend/src/features/chat/presets.ts": barrelExport,
        "frontend/src/features/chat/WorkflowPresetDialog.tsx": `
import { ${importClause} } from "./presets";
export const WorkflowPresetDialog = ({ open }) => (
  <Dialog open={open}><DialogContent><${mountedName} /></DialogContent></Dialog>
);
`,
      });
      expect(runCheck(root).map((issue) => issue.message)).toEqual([
        expect.stringContaining(`Query owner component ${mountedName}`),
      ]);
    },
  );

  it("allows barrel query-owner child components conditionally mounted by open state", () => {
    const root = createProject({
      "frontend/src/hooks/api/useWorkflowPresets.ts": queryHook,
      "frontend/src/features/chat/WorkflowPresetList.tsx": ownerComponent,
      "frontend/src/features/chat/presets.ts": "export { WorkflowPresetList } from './WorkflowPresetList';",
      "frontend/src/features/chat/WorkflowPresetDialog.tsx": `
import { WorkflowPresetList } from "./presets";
export const WorkflowPresetDialog = ({ open }) => (
  <Dialog open={open}><DialogContent>{open && <WorkflowPresetList />}</DialogContent></Dialog>
);
`,
    });
    expect(runCheck(root)).toHaveLength(0);
  });

  it.each([
    [
      "anonymous default function declaration",
      `
import { useWorkflowPresets } from "@/hooks/api/useWorkflowPresets";
export default function () {
  const result = useWorkflowPresets();
  return <div>{result.data}</div>;
}
`,
    ],
    [
      "anonymous default arrow function",
      `
import { useWorkflowPresets } from "@/hooks/api/useWorkflowPresets";
export default () => {
  const result = useWorkflowPresets();
  return <div>{result.data}</div>;
};
`,
    ],
  ])("flags query-owner child components exported as %s", (_caseName, defaultOwnerComponent) => {
    const root = createProject({
      "frontend/src/hooks/api/useWorkflowPresets.ts": queryHook,
      "frontend/src/features/chat/WorkflowPresetList.tsx": defaultOwnerComponent,
      "frontend/src/features/chat/WorkflowPresetDialog.tsx": `
import WorkflowPresetList from "./WorkflowPresetList";
export const WorkflowPresetDialog = ({ open }) => (
  <Dialog open={open}><DialogContent><WorkflowPresetList /></DialogContent></Dialog>
);
`,
    });
    expect(runCheck(root).map((issue) => issue.message)).toEqual([
      expect.stringContaining("Query owner component WorkflowPresetList"),
    ]);
  });

  it.each([
    ["<Presets.WorkflowPresetList />", 1],
    ["open && <Presets.WorkflowPresetList />", 0],
  ])("handles namespace imported query-owner child components: %s", (childExpression, issueCount) => {
    const root = createProject({
      "frontend/src/hooks/api/useWorkflowPresets.ts": queryHook,
      "frontend/src/features/chat/WorkflowPresetList.tsx": ownerComponent,
      "frontend/src/features/chat/presets.ts": "export { WorkflowPresetList } from './WorkflowPresetList';",
      "frontend/src/features/chat/WorkflowPresetDialog.tsx": `
import * as Presets from "./presets";
export const WorkflowPresetDialog = ({ open }) => (
  <Dialog open={open}><DialogContent>{${childExpression}}</DialogContent></Dialog>
);
`,
    });
    expect(runCheck(root)).toHaveLength(issueCount);
  });
});

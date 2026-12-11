import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { afterEach, describe, expect, it } from "vitest";
import { runCheck } from "./check-frontend-hidden-query";

const temporaryDirectories: string[] = [];

const createProject = (files: Record<string, string>) => {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), "frontend-hidden-query-"));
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
export const useWorkflowPresets = (options?: { enabled?: boolean }) => useApiQuery({ enabled: options?.enabled });
export const useImportWorkflowPreset = () => ({ mutate: () => undefined });
`;
describe("check-frontend-hidden-query", () => {
  afterEach(() => {
    for (const directory of temporaryDirectories) fs.rmSync(directory, { recursive: true, force: true });
    temporaryDirectories.length = 0;
  });
  it("flags query hooks inside hidden dialogs when not connected to open state", () => {
    const root = createProject({
      "frontend/src/hooks/api/useWorkflowPresets.ts": queryHook,
      "frontend/src/features/chat/WorkflowPresetDialog.tsx": `
export const WorkflowPresetDialog = ({ open }) => {
  const result = useWorkflowPresets();
  return <Dialog open={open}><DialogContent>{result.data}</DialogContent></Dialog>;
};
`,
    });
    expect(runCheck(root)).toHaveLength(1);
  });

  it("flags aliased query hooks inside hidden dialogs when not connected to open state", () => {
    const root = createProject({
      "frontend/src/hooks/api/useWorkflowPresets.ts": queryHook,
      "frontend/src/features/chat/WorkflowPresetDialog.tsx": `
import { useWorkflowPresets as usePresets } from "@/hooks/api/useWorkflowPresets";
export const WorkflowPresetDialog = ({ open }) => {
  const result = usePresets();
  return <Dialog open={open}><DialogContent>{result.data}</DialogContent></Dialog>;
};
`,
    });
    expect(runCheck(root).map((issue) => issue.message)).toEqual([expect.stringContaining("Query hook usePresets")]);
  });

  it("allows hidden dialog queries with an enabled option", () => {
    const root = createProject({
      "frontend/src/hooks/api/useWorkflowPresets.ts": queryHook,
      "frontend/src/features/chat/WorkflowPresetDialog.tsx": `
export const WorkflowPresetDialog = ({ open }) => {
  const result = useWorkflowPresets({ enabled: open });
  return <Dialog open={open}><DialogContent>{result.data}</DialogContent></Dialog>;
};
`,
    });
    expect(runCheck(root)).toHaveLength(0);
  });

  it.each(["true", "canLoad", "hasPermission", "!open"])(
    "flags enabled options that are not gated by open state: %s",
    (enabledExpression) => {
      const root = createProject({
        "frontend/src/hooks/api/useWorkflowPresets.ts": queryHook,
        "frontend/src/features/chat/WorkflowPresetDialog.tsx": `
export const WorkflowPresetDialog = ({ open, canLoad, hasPermission }) => {
  const result = useWorkflowPresets({ enabled: ${enabledExpression} });
  return <Dialog open={open}><DialogContent>{result.data}</DialogContent></Dialog>;
};
`,
      });
      expect(runCheck(root)).toHaveLength(1);
    },
  );

  it.each(["props.open", "isOpen", "open && item !== null", "Boolean(open)"])(
    "allows enabled options gated by open state: %s",
    (enabledExpression) => {
      const root = createProject({
        "frontend/src/hooks/api/useWorkflowPresets.ts": queryHook,
        "frontend/src/features/chat/WorkflowPresetDialog.tsx": `
export const WorkflowPresetDialog = (props) => {
  const { open, isOpen, item } = props;
  const result = useWorkflowPresets({ enabled: ${enabledExpression} });
  return <Dialog open={open}><DialogContent>{result.data}</DialogContent></Dialog>;
};
`,
      });
      expect(runCheck(root)).toHaveLength(0);
    },
  );

  it("allows conditionally mounted list owners outside the dialog shell", () => {
    const root = createProject({
      "frontend/src/hooks/api/useWorkflowPresets.ts": queryHook,
      "frontend/src/features/media/MediaReferencesDialog.tsx": `
function MediaReferencesList({ open }) {
  const result = useWorkflowPresets({ enabled: open });
  return <ul>{result.data}</ul>;
}
export const MediaReferencesDialog = ({ open, item }) => (
  <Dialog open={open}><DialogContent>{item && <MediaReferencesList open={open} />}</DialogContent></Dialog>
);
`,
    });
    expect(runCheck(root)).toHaveLength(0);
  });
  it("flags ungated query-owner child components mounted inside hidden dialogs", () => {
    const root = createProject({
      "frontend/src/hooks/api/useWorkflowPresets.ts": queryHook,
      "frontend/src/features/chat/WorkflowPresetDialog.tsx": `
function WorkflowPresetList() {
  const result = useWorkflowPresets();
  return <div>{result.data}</div>;
}
export const WorkflowPresetDialog = ({ open }) => (
  <Dialog open={open}><DialogContent><WorkflowPresetList /></DialogContent></Dialog>
);
`,
    });
    expect(runCheck(root).map((issue) => issue.message)).toEqual([
      expect.stringContaining("Query owner component WorkflowPresetList"),
    ]);
  });

  it("flags aliased query-owner child components mounted inside hidden dialogs", () => {
    const root = createProject({
      "frontend/src/hooks/api/useWorkflowPresets.ts": queryHook,
      "frontend/src/features/chat/WorkflowPresetDialog.tsx": `
import { useWorkflowPresets as usePresets } from "@/hooks/api/useWorkflowPresets";
function WorkflowPresetList() {
  const result = usePresets();
  return <div>{result.data}</div>;
}
export const WorkflowPresetDialog = ({ open }) => (
  <Dialog open={open}><DialogContent><WorkflowPresetList /></DialogContent></Dialog>
);
`,
    });
    expect(runCheck(root).map((issue) => issue.message)).toEqual([
      expect.stringContaining("Query owner component WorkflowPresetList"),
    ]);
  });

  it("flags imported query-owner child components mounted inside hidden dialogs", () => {
    const root = createProject({
      "frontend/src/hooks/api/useWorkflowPresets.ts": queryHook,
      "frontend/src/features/chat/WorkflowPresetList.tsx": `
import { useWorkflowPresets } from "@/hooks/api/useWorkflowPresets";
export function WorkflowPresetList() {
  const result = useWorkflowPresets();
  return <div>{result.data}</div>;
}
`,
      "frontend/src/features/chat/WorkflowPresetDialog.tsx": `
import { WorkflowPresetList } from "./WorkflowPresetList";
export const WorkflowPresetDialog = ({ open }) => (
  <Dialog open={open}><DialogContent><WorkflowPresetList /></DialogContent></Dialog>
);
`,
    });
    expect(runCheck(root).map((issue) => issue.message)).toEqual([
      expect.stringContaining("Query owner component WorkflowPresetList"),
    ]);
  });

  it("flags aliased imported query-owner child components mounted inside hidden dialogs", () => {
    const root = createProject({
      "frontend/src/hooks/api/useWorkflowPresets.ts": queryHook,
      "frontend/src/features/chat/WorkflowPresetList.tsx": `
import { useWorkflowPresets } from "@/hooks/api/useWorkflowPresets";
export const WorkflowPresetList = () => {
  const result = useWorkflowPresets();
  return <div>{result.data}</div>;
};
`,
      "frontend/src/features/chat/WorkflowPresetDialog.tsx": `
import { WorkflowPresetList as PresetList } from "@/features/chat/WorkflowPresetList";
export const WorkflowPresetDialog = ({ open }) => (
  <Dialog open={open}><DialogContent><PresetList /></DialogContent></Dialog>
);
`,
    });
    expect(runCheck(root).map((issue) => issue.message)).toEqual([
      expect.stringContaining("Query owner component PresetList"),
    ]);
  });

  it("flags default imported query-owner child components mounted inside hidden dialogs", () => {
    const root = createProject({
      "frontend/src/hooks/api/useWorkflowPresets.ts": queryHook,
      "frontend/src/features/chat/WorkflowPresetList.tsx": `
import { useWorkflowPresets } from "@/hooks/api/useWorkflowPresets";
export default function WorkflowPresetList() {
  const result = useWorkflowPresets();
  return <div>{result.data}</div>;
}
`,
      "frontend/src/features/chat/WorkflowPresetDialog.tsx": `
import PresetList from "./WorkflowPresetList";
export const WorkflowPresetDialog = ({ open }) => (
  <Dialog open={open}><DialogContent><PresetList /></DialogContent></Dialog>
);
`,
    });
    expect(runCheck(root).map((issue) => issue.message)).toEqual([
      expect.stringContaining("Query owner component PresetList"),
    ]);
  });

  it.each([
    ["WorkflowPresetList", "WorkflowPresetList"],
    ["WorkflowPresetList as ExportedWorkflowPresetList", "ExportedWorkflowPresetList"],
  ])(
    "flags imported query-owner child components exported by same-file named export declarations: %s",
    (exportClause, importedName) => {
      const root = createProject({
        "frontend/src/hooks/api/useWorkflowPresets.ts": queryHook,
        "frontend/src/features/chat/WorkflowPresetList.tsx": `
import { useWorkflowPresets } from "@/hooks/api/useWorkflowPresets";
const WorkflowPresetList = () => {
  const result = useWorkflowPresets();
  return <div>{result.data}</div>;
};
export { ${exportClause} };
`,
        "frontend/src/features/chat/WorkflowPresetDialog.tsx": `
import { ${importedName} } from "./WorkflowPresetList";
export const WorkflowPresetDialog = ({ open }) => (
  <Dialog open={open}><DialogContent><${importedName} /></DialogContent></Dialog>
);
`,
      });
      expect(runCheck(root).map((issue) => issue.message)).toEqual([
        expect.stringContaining(`Query owner component ${importedName}`),
      ]);
    },
  );

  it("allows imported query-owner child components conditionally mounted by open state", () => {
    const root = createProject({
      "frontend/src/hooks/api/useWorkflowPresets.ts": queryHook,
      "frontend/src/features/chat/WorkflowPresetList.tsx": `
import { useWorkflowPresets } from "@/hooks/api/useWorkflowPresets";
export function WorkflowPresetList() {
  const result = useWorkflowPresets();
  return <div>{result.data}</div>;
}
`,
      "frontend/src/features/chat/WorkflowPresetDialog.tsx": `
import { WorkflowPresetList } from "./WorkflowPresetList";
export const WorkflowPresetDialog = ({ open }) => (
  <Dialog open={open}><DialogContent>{open && <WorkflowPresetList />}</DialogContent></Dialog>
);
`,
    });
    expect(runCheck(root)).toHaveLength(0);
  });

  it.each([
    ["open", 0],
    ["canLoad", 1],
  ])("checks enabled-like child props against open state: %s", (enabledExpression, issueCount) => {
    const root = createProject({
      "frontend/src/hooks/api/useWorkflowPresets.ts": queryHook,
      "frontend/src/features/chat/WorkflowPresetDialog.tsx": `
function WorkflowPresetList({ providerInfoQueryEnabled }) {
  return <div>{useWorkflowPresets({ enabled: providerInfoQueryEnabled }).data}</div>;
}
export const WorkflowPresetDialog = ({ open, canLoad }) => (
  <Dialog open={open}><DialogContent><WorkflowPresetList providerInfoQueryEnabled={${enabledExpression}} /></DialogContent></Dialog>
);
`,
    });
    expect(runCheck(root)).toHaveLength(issueCount);
  });

  it("flags ungated query-owner child components mounted through fragments inside hidden dialogs", () => {
    const root = createProject({
      "frontend/src/hooks/api/useWorkflowPresets.ts": queryHook,
      "frontend/src/features/chat/WorkflowPresetDialog.tsx": `
function WorkflowPresetList() {
  const result = useWorkflowPresets();
  return <div>{result.data}</div>;
}
export const WorkflowPresetDialog = ({ open }) => (
  <Dialog open={open}><DialogContent><><WorkflowPresetList /></></DialogContent></Dialog>
);
`,
    });
    expect(runCheck(root).map((issue) => issue.message)).toEqual([
      expect.stringContaining("Query owner component WorkflowPresetList"),
    ]);
  });

  it.each([
    "open && <WorkflowPresetList />",
    "isOpen ? <WorkflowPresetList /> : null",
    "!open ? null : <WorkflowPresetList />",
  ])("allows query-owner child components conditionally mounted by open state: %s", (childExpression) => {
    const root = createProject({
      "frontend/src/hooks/api/useWorkflowPresets.ts": queryHook,
      "frontend/src/features/chat/WorkflowPresetDialog.tsx": `
function WorkflowPresetList() {
  const result = useWorkflowPresets();
  return <div>{result.data}</div>;
}
export const WorkflowPresetDialog = ({ open, isOpen }) => (
  <Dialog open={open}><DialogContent>{${childExpression}}</DialogContent></Dialog>
);
`,
    });
    expect(runCheck(root)).toHaveLength(0);
  });

  it.each(["open ? null : <WorkflowPresetList />", "!open ? <WorkflowPresetList /> : null"])(
    "flags query-owner child components mounted in the closed branch of open-state conditionals: %s",
    (childExpression) => {
      const root = createProject({
        "frontend/src/hooks/api/useWorkflowPresets.ts": queryHook,
        "frontend/src/features/chat/WorkflowPresetDialog.tsx": `
function WorkflowPresetList() {
  const result = useWorkflowPresets();
  return <div>{result.data}</div>;
}
export const WorkflowPresetDialog = ({ open }) => (
  <Dialog open={open}><DialogContent>{${childExpression}}</DialogContent></Dialog>
);
`,
      });
      expect(runCheck(root).map((issue) => issue.message)).toEqual([
        expect.stringContaining("Query owner component WorkflowPresetList"),
      ]);
    },
  );

  it.each(["fallback || <WorkflowPresetList />", "fallback ?? <WorkflowPresetList />"])(
    "flags query-owner child components mounted as ungated fallback expressions: %s",
    (childExpression) => {
      const root = createProject({
        "frontend/src/hooks/api/useWorkflowPresets.ts": queryHook,
        "frontend/src/features/chat/WorkflowPresetDialog.tsx": `
function WorkflowPresetList() {
  const result = useWorkflowPresets();
  return <div>{result.data}</div>;
}
export const WorkflowPresetDialog = ({ open, fallback }) => (
  <Dialog open={open}><DialogContent>{${childExpression}}</DialogContent></Dialog>
);
`,
      });
      expect(runCheck(root).map((issue) => issue.message)).toEqual([
        expect.stringContaining("Query owner component WorkflowPresetList"),
      ]);
    },
  );

  it("allows reasoned exemptions for staged hidden-query migrations", () => {
    const root = createProject({
      "frontend/src/hooks/api/useWorkflowPresets.ts": queryHook,
      "frontend/src/features/chat/WorkflowPresetDialog.tsx": `
export const WorkflowPresetDialog = ({ open }) => {
  // lint: hidden-query-exempt - staged refactor keeps current eager prefetch behavior until open-state gating lands
  const result = useWorkflowPresets();
  return <Dialog open={open}><DialogContent>{result.data}</DialogContent></Dialog>;
};
`,
    });
    expect(runCheck(root)).toHaveLength(0);
  });

  it("requires hidden-query exemptions to include a reason", () => {
    const root = createProject({
      "frontend/src/hooks/api/useWorkflowPresets.ts": queryHook,
      "frontend/src/features/chat/WorkflowPresetDialog.tsx": `
export const WorkflowPresetDialog = ({ open }) => {
  // lint: hidden-query-exempt
  const result = useWorkflowPresets();
  return <Dialog open={open}><DialogContent>{result.data}</DialogContent></Dialog>;
};
`,
    });
    expect(runCheck(root).map((issue) => issue.message)).toEqual([
      expect.stringContaining('requires "lint: hidden-query-exempt - <reason>"'),
      expect.stringContaining("Query hook useWorkflowPresets"),
    ]);
  });
});

import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { afterEach, describe, expect, it } from "vitest";
import { runCheck } from "./check-form-reset-effect";

const temporaryDirectories: string[] = [];

const createProject = (files: Record<string, string>) => {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), "form-reset-effect-"));
  for (const [relativePath, source] of Object.entries(files)) {
    const filePath = path.join(root, relativePath);
    fs.mkdirSync(path.dirname(filePath), { recursive: true });
    fs.writeFileSync(filePath, source, "utf8");
  }
  temporaryDirectories.push(root);
  return root;
};

describe("check-form-reset-effect", () => {
  afterEach(() => {
    for (const directory of temporaryDirectories) fs.rmSync(directory, { recursive: true, force: true });
    temporaryDirectories.length = 0;
  });

  it("flags destructured reset calls inside a useEffect callback", () => {
    const root = createProject({
      "frontend/src/features/settings/Form.tsx": `
export const Form = () => {
  const { reset } = useForm();
  useEffect(() => {
    reset(values);
  }, [reset, values]);
};
`,
    });

    expect(runCheck(root).map((issue) => issue.message)).toEqual([
      "Do not reset a useForm draft inside useEffect; use the shared form draft synchronization hook.",
    ]);
  });

  it("flags property reset calls and aliases obtained from useForm", () => {
    const root = createProject({
      "frontend/src/features/settings/Form.tsx": `
export const Form = () => {
  const form = useForm();
  const { reset: resetDraft } = form;
  useEffect(() => {
    form.reset(values);
    resetDraft(otherValues);
  }, [form, resetDraft, values, otherValues]);
};
`,
    });

    expect(runCheck(root)).toHaveLength(2);
  });

  it("detects the five migrated baseline owners and ignores a provider state update", () => {
    const targetPaths = [
      "frontend/src/features/account/components/ProfileForm.tsx",
      "frontend/src/features/settings/admin/components/AdminChatStreamingSettingsForm.tsx",
      "frontend/src/features/settings/admin/components/AdminExportSettingsForm.tsx",
      "frontend/src/features/settings/admin/components/AdminMaintenanceSettingsForm.tsx",
      "frontend/src/features/settings/admin/components/AdminMediaSettingsForm.tsx",
    ];
    const files = Object.fromEntries(
      targetPaths.map((filePath) => [
        filePath,
        "export const Form = () => { const form = useForm(); useEffect(() => form.reset(values), [form, values]); };",
      ]),
    );
    const root = createProject({
      ...files,
      "frontend/src/hooks/useUserSetting.tsx": `
export const UserSettingProvider = () => {
  const [setting, setSetting] = useState(defaultSetting);
  const form = useForm();
  useEffect(() => setSetting(latestSetting), [latestSetting]);
  return <>{form.formState.isDirty ? "dirty" : setting.name}</>;
};
`,
    });

    expect(
      runCheck(root)
        .map((issue) => issue.file)
        .sort(),
    ).toEqual([...targetPaths].sort());
  });

  it("does not flag resets outside useEffect callbacks or unrelated reset methods", () => {
    const root = createProject({
      "frontend/src/features/settings/Form.tsx": `
export const Form = () => {
  const form = useForm();
  useEffect(() => {
    subscribe(() => form.reset(values));
  }, []);
  return <button onClick={() => form.reset(values)}>Discard</button>;
};
`,
      "frontend/src/features/settings/Other.tsx": `
export const Other = () => {
  useEffect(() => otherForm.reset(values), [values]);
};
`,
    });

    expect(runCheck(root)).toHaveLength(0);
  });

  it("allows a reasoned exemption and rejects an exemption without a reason", () => {
    const root = createProject({
      "frontend/src/features/settings/Exempt.tsx": `
export const Exempt = () => {
  const form = useForm();
  useEffect(() => {
    // lint: form-reset-effect-exempt - legacy provider synchronization remains until its owner migrates
    form.reset(values);
  }, [form, values]);
};
`,
      "frontend/src/features/settings/Malformed.tsx": `
export const Malformed = () => {
  const { reset } = useForm();
  useEffect(() => {
    // lint: form-reset-effect-exempt
    reset(values);
  }, [reset, values]);
};
`,
    });

    expect(runCheck(root).map((issue) => issue.message)).toEqual([
      'Form reset effect exemption requires "lint: form-reset-effect-exempt - <reason>".',
      "Do not reset a useForm draft inside useEffect; use the shared form draft synchronization hook.",
    ]);
  });
});

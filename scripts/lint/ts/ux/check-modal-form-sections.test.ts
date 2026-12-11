import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { afterEach, describe, expect, it } from "vitest";
import { runCheck } from "./check-modal-form-sections";

const tempDirs: string[] = [];

const createProject = (content: string) => {
  const rootDir = fs.mkdtempSync(path.join(os.tmpdir(), "modal-form-sections-"));
  const filePath = path.join(rootDir, "frontend", "src", "feature.tsx");
  fs.mkdirSync(path.dirname(filePath), { recursive: true });
  fs.writeFileSync(filePath, content, "utf8");
  tempDirs.push(rootDir);
  return rootDir;
};

afterEach(() => {
  for (const dir of tempDirs) fs.rmSync(dir, { recursive: true, force: true });
  tempDirs.length = 0;
});

describe("check-modal-form-sections", () => {
  it("requires FormModalTemplate consumers to render their body through ModalFormBody", () => {
    const rootDir = createProject(`
      import { FormModalTemplate } from "@/components/layout/modal-templates";
      import { FormField } from "@/components/ui/form-field";
      export const Feature = () => (
        <FormModalTemplate open onOpenChange={() => undefined} category="chat" title="Form">
          <form>
            <FormField control={null} name="a" type="text" label="A" />
          </form>
        </FormModalTemplate>
      );
    `);

    expect(runCheck(rootDir)[0]?.message).toContain("ModalFormBody");
  });

  it("rejects a field placed directly under ModalFormBody instead of ModalFormSection", () => {
    const rootDir = createProject(`
      import { FormModalTemplate, ModalFormBody } from "@/components/layout/modal-templates";
      import { FormField } from "@/components/ui/form-field";
      export const Feature = () => (
        <FormModalTemplate open onOpenChange={() => undefined} category="chat" title="Form">
          <form>
            <ModalFormBody>
              <FormField control={null} name="a" type="text" label="A" />
            </ModalFormBody>
          </form>
        </FormModalTemplate>
      );
    `);

    const issues = runCheck(rootDir);
    expect(issues).toHaveLength(1);
    expect(issues[0]?.message).toContain("FormField must be nested under ModalFormSection");
  });

  it("allows a single untitled ModalFormSection", () => {
    const rootDir = createProject(`
      import { FormModalTemplate, ModalFormBody, ModalFormSection } from "@/components/layout/modal-templates";
      import { FormField } from "@/components/ui/form-field";
      export const Feature = () => (
        <FormModalTemplate open onOpenChange={() => undefined} category="chat" title="Form">
          <form>
            <ModalFormBody>
              <ModalFormSection>
                <FormField control={null} name="a" type="text" label="A" />
              </ModalFormSection>
            </ModalFormBody>
          </form>
        </FormModalTemplate>
      );
    `);

    expect(runCheck(rootDir)).toHaveLength(0);
  });

  it("rejects a multi-section modal when one sibling section has no title", () => {
    const rootDir = createProject(`
      import { FormModalTemplate, ModalFormBody, ModalFormSection } from "@/components/layout/modal-templates";
      import { FormField } from "@/components/ui/form-field";
      export const Feature = () => (
        <FormModalTemplate open onOpenChange={() => undefined} category="chat" title="Form">
          <form>
            <ModalFormBody>
              <ModalFormSection>
                <FormField control={null} name="a" type="text" label="A" />
              </ModalFormSection>
              {true && (
                <ModalFormSection title="Advanced">
                  <FormField control={null} name="b" type="text" label="B" />
                </ModalFormSection>
              )}
            </ModalFormBody>
          </form>
        </FormModalTemplate>
      );
    `);

    const issues = runCheck(rootDir);
    expect(issues).toHaveLength(1);
    expect(issues[0]?.message).toContain("must all provide a title");
  });

  it("rejects a nested composite field placed outside ModalFormSection", () => {
    const rootDir = createProject(`
      import { FormModalTemplate, ModalFormBody } from "@/components/layout/modal-templates";
      import { UserExpirationField } from "@/features/users/components/UserExpirationField";
      export const Feature = () => (
        <FormModalTemplate open onOpenChange={() => undefined} category="chat" title="Form">
          <form>
            <ModalFormBody>
              <div className="wrapper">
                <UserExpirationField value={null} onChange={() => undefined} />
              </div>
            </ModalFormBody>
          </form>
        </FormModalTemplate>
      );
    `);

    const issues = runCheck(rootDir);
    expect(issues).toHaveLength(1);
    expect(issues[0]?.message).toContain("UserExpirationField must be nested under ModalFormSection");
  });

  it("rejects a bespoke fieldset wrapper inside a FormModalTemplate body", () => {
    const rootDir = createProject(`
      import { FormModalTemplate, ModalFormBody, ModalFormSection } from "@/components/layout/modal-templates";
      import { FormField } from "@/components/ui/form-field";
      export const Feature = () => (
        <FormModalTemplate open onOpenChange={() => undefined} category="chat" title="Form">
          <form>
            <ModalFormBody>
              <ModalFormSection>
                <FormField control={null} name="a" type="text" label="A" />
              </ModalFormSection>
              <fieldset className="rounded-md border p-4">
                <legend>Extra</legend>
                <FormField control={null} name="b" type="text" label="B" />
              </fieldset>
            </ModalFormBody>
          </form>
        </FormModalTemplate>
      );
    `);

    const issues = runCheck(rootDir);
    expect(issues.some((issue) => issue.message.includes("bespoke fieldset"))).toBe(true);
  });

  it("accepts fields and composite fields nested under ModalFormSection, including approved auxiliary content", () => {
    const rootDir = createProject(`
      import { FormModalTemplate, ModalFormBody, ModalFormSection } from "@/components/layout/modal-templates";
      import { FormField } from "@/components/ui/form-field";
      import { PasswordRequirements } from "@/components/auth/PasswordRequirements";
      export const Feature = () => (
        <FormModalTemplate open onOpenChange={() => undefined} category="chat" title="Form">
          <form>
            <ModalFormBody>
              <ModalFormSection title="Basic">
                <PasswordRequirements password="" />
                <FormField control={null} name="a" type="text" label="A" />
              </ModalFormSection>
              <ModalFormSection title="Advanced">
                <FormField control={null} name="b" type="text" label="B" />
              </ModalFormSection>
            </ModalFormBody>
          </form>
        </FormModalTemplate>
      );
    `);

    expect(runCheck(rootDir)).toHaveLength(0);
  });

  it("accepts a complete modal-form-section exemption with owner and follow-up", () => {
    const rootDir = createProject(`
      import { FormModalTemplate, ModalFormBody } from "@/components/layout/modal-templates";
      import { FormField } from "@/components/ui/form-field";
      export const Feature = () => (
        <FormModalTemplate open onOpenChange={() => undefined} category="chat" title="Form">
          <form>
            <ModalFormBody>
              {/* lint: modal-form-section-exempt - narrow legacy surface; owner=feature; follow-up=tracked-task */}
              <FormField control={null} name="a" type="text" label="A" />
            </ModalFormBody>
          </form>
        </FormModalTemplate>
      );
    `);

    expect(runCheck(rootDir)).toHaveLength(0);
  });

  it("rejects an incomplete modal-form-section exemption missing owner or follow-up", () => {
    const rootDir = createProject(`
      import { FormModalTemplate, ModalFormBody } from "@/components/layout/modal-templates";
      import { FormField } from "@/components/ui/form-field";
      export const Feature = () => (
        <FormModalTemplate open onOpenChange={() => undefined} category="chat" title="Form">
          <form>
            <ModalFormBody>
              {/* lint: modal-form-section-exempt - narrow legacy surface */}
              <FormField control={null} name="a" type="text" label="A" />
            </ModalFormBody>
          </form>
        </FormModalTemplate>
      );
    `);

    expect(runCheck(rootDir)).toHaveLength(1);
  });

  it("ignores files that do not import FormModalTemplate", () => {
    const rootDir = createProject(`
      import { DetailModalTemplate } from "@/components/layout/modal-templates";
      export const Feature = () => (
        <DetailModalTemplate open onOpenChange={() => undefined} category="chat" title="Details">
          <div>content</div>
        </DetailModalTemplate>
      );
    `);

    expect(runCheck(rootDir)).toHaveLength(0);
  });
});

import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import type { VisualCategory } from "@/constants/visual-categories";
import { SETTING_APPLY_STATE } from "@/types/api/contracts.gen";
import {
  SettingsApplyStateNotice,
  SettingsFormRow,
  SettingsGroup,
  SettingsSection,
  settingsDefaultNone,
  settingsDefaultShown,
} from "./settings";

const testCategory: VisualCategory = "chat";

describe("settings body primitives", () => {
  it("provides a plain page-level section above nested settings groups", () => {
    render(
      <SettingsSection title="Upload and processing" description="Configure media behavior" category={testCategory}>
        <SettingsGroup title="Image resize" headingLevel="h3" category={testCategory}>
          <SettingsFormRow
            defaultHint={{ kind: "none", reason: "bootstrap" }}
            label={<label htmlFor="resize">Resize</label>}
            control={<Input id="resize" aria-label="Resize" />}
          />
        </SettingsGroup>
      </SettingsSection>,
    );

    const sectionHeading = screen.getByRole("heading", { level: 2, name: "Upload and processing" });
    expect(sectionHeading).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 3, name: "Image resize" })).toBeInTheDocument();
    expect(screen.getByText("Configure media behavior")).toBeInTheDocument();
    expect(sectionHeading.parentElement?.parentElement?.parentElement?.parentElement).toHaveClass(
      "bg-sky-100",
      "rounded-md",
    );
    const h3Heading = screen.getByRole("heading", { level: 3, name: "Image resize" });
    expect(h3Heading.parentElement?.parentElement?.parentElement?.parentElement).toHaveClass("bg-sky-50", "rounded-md");
    const group = h3Heading.closest("section");
    expect(group).not.toHaveClass("rounded-lg", "border");
    expect(group).toHaveClass("space-y-3");
  });

  it("keeps category color visible on top-level settings sections", () => {
    render(
      <SettingsSection title="Image Processing" category={testCategory}>
        <SettingsFormRow
          defaultHint={{ kind: "none", reason: "bootstrap" }}
          label="Resize"
          control={<Input aria-label="Resize" />}
        />
      </SettingsSection>,
    );

    const heading = screen.getByRole("heading", { name: "Image Processing" });
    expect(heading.parentElement?.parentElement?.parentElement?.parentElement).toHaveClass("bg-sky-100");
  });

  it("uses hierarchy and a subtle category-colored section header", () => {
    render(
      <SettingsGroup title="Display" description="Display settings" category={testCategory}>
        <SettingsFormRow
          defaultHint={{ kind: "none", reason: "bootstrap" }}
          dirty
          label={<label htmlFor="theme">Theme</label>}
          control={<Input id="theme" aria-label="Theme" />}
        />
      </SettingsGroup>,
    );

    const heading = screen.getByRole("heading", { name: "Display" });
    const group = heading.closest("section");

    expect(group).not.toHaveClass("rounded-lg", "border");
    expect(group).toHaveClass("space-y-5");
    expect(heading.parentElement?.parentElement?.parentElement?.parentElement).toHaveClass("bg-sky-100");
    expect(screen.getByLabelText("Theme")).toHaveClass("touch-target");
    expect(screen.getByLabelText("Theme").closest('[data-dirty="true"]')).not.toBeNull();
  });

  it("keeps validation errors as an alert inside the field row", () => {
    render(
      <SettingsGroup title="Logging" category={testCategory}>
        <SettingsFormRow
          defaultHint={{ kind: "none", reason: "bootstrap" }}
          dirty={false}
          label={<label htmlFor="level">Level</label>}
          control={<Input id="level" aria-label="Level" />}
          feedback={{ error: "Select a logging level" }}
        />
      </SettingsGroup>,
    );

    expect(screen.getByRole("alert")).toHaveTextContent("Select a logging level");
  });

  it("keeps warning, disabled, and dirty state visible through shared settings owners", () => {
    render(
      <SettingsGroup title="Runtime" category={testCategory}>
        <SettingsFormRow
          defaultHint={{ kind: "none", reason: "bootstrap" }}
          label={<label htmlFor="locked-setting">Locked setting</label>}
          control={
            <Checkbox id="locked-setting" aria-label="Locked setting" checked disabled onCheckedChange={() => {}} />
          }
        />
        <SettingsApplyStateNotice
          state={SETTING_APPLY_STATE.PENDING_RESTART}
          activeValues={[{ label: "Configured value", value: "next" }]}
        />
      </SettingsGroup>,
    );

    expect(screen.getByRole("checkbox", { name: "Locked setting" })).toBeChecked();
    expect(screen.getByRole("checkbox", { name: "Locked setting" })).toBeDisabled();
    expect(screen.getByText(/after the server restarts/i)).toBeInTheDocument();
    expect(screen.getByText("Configured value")).toBeInTheDocument();
  });

  it("renders a shown default hint in the same row as the control, for form and inline rows", () => {
    render(
      <>
        <SettingsFormRow
          defaultHint={settingsDefaultShown(<span>form hint</span>)}
          label={<label htmlFor="a">A</label>}
          control={<Input id="a" />}
        />
        <SettingsFormRow
          layout={{ variant: "inline" }}
          defaultHint={settingsDefaultShown(<span>inline hint</span>)}
          label={<label htmlFor="b">B</label>}
          control={<Checkbox id="b" />}
        />
      </>,
    );

    expect(screen.getByText("form hint").parentElement).toBe(screen.getByLabelText("A").parentElement);
    expect(screen.getByText("inline hint")).toBeInTheDocument();
  });

  it("renders no hint for a row that declares why it has no default", () => {
    const { container } = render(
      <SettingsFormRow
        defaultHint={settingsDefaultNone("action")}
        label={<label htmlFor="c">C</label>}
        control={<Input id="c" />}
      />,
    );

    expect(container).not.toHaveTextContent("Default");
  });
});

import { render, screen } from "@testing-library/react";
import { useForm } from "react-hook-form";
import { describe, expect, it } from "vitest";
import { ModalFormBody, ModalFormSection } from "@/components/layout/modal-body";
import { FormField } from "@/components/ui/form-field";

function ModalFieldHarness({ density }: { density: "standard" | "compact" }) {
  const { control } = useForm<{ name: string }>({ defaultValues: { name: "" } });
  return (
    <ModalFormBody density={density}>
      <ModalFormSection title="Configuration">
        <FormField control={control} name="name" type="text" label="Name" description="Help text" />
      </ModalFormSection>
    </ModalFormBody>
  );
}

describe("ModalFormSection", () => {
  it("renders children without heading DOM when title is omitted", () => {
    render(
      <ModalFormSection>
        <div data-testid="field-a">Field A</div>
      </ModalFormSection>,
    );

    expect(screen.getByTestId("field-a")).toBeInTheDocument();
    expect(screen.queryByRole("heading")).not.toBeInTheDocument();
    expect(screen.getByTestId("field-a").parentElement).not.toHaveClass("pl-4");
  });

  it("renders a real h3 using the SECTION_HEADING.h3 token when title is provided", () => {
    render(
      <ModalFormSection title="Connection">
        <div>Field</div>
      </ModalFormSection>,
    );

    const heading = screen.getByRole("heading", { level: 3, name: "Connection" });
    expect(heading).toHaveClass("bg-muted/20", "rounded-md");
    expect(heading.querySelector("div")).toHaveClass("text-base", "font-semibold");
    expect(heading.nextElementSibling).toHaveClass("pl-4");
  });

  it("uses modal density for section, field, and control-help spacing", () => {
    render(<ModalFieldHarness density="compact" />);

    const heading = screen.getByRole("heading", { level: 3, name: "Configuration" });
    const section = heading.parentElement;
    const field = screen.getByLabelText("Name");

    expect(section).toHaveClass("space-y-2");
    expect(heading.nextElementSibling).toHaveClass("pl-4");
    expect(field.parentElement).toHaveClass("space-y-1.5");
    expect(field.parentElement).not.toHaveClass("space-y-2");
  });

  it("keeps standard modal spacing as the default", () => {
    render(<ModalFieldHarness density="standard" />);

    const heading = screen.getByRole("heading", { level: 3, name: "Configuration" });
    expect(heading.parentElement).toHaveClass("space-y-3");
    expect(heading.nextElementSibling).toHaveClass("pl-4");
    expect(screen.getByLabelText("Name").parentElement).toHaveClass("space-y-2");
  });

  it("gives each sibling section with a title its own h3", () => {
    render(
      <>
        <ModalFormSection title="Basic settings">
          <div>Basic field</div>
        </ModalFormSection>
        <ModalFormSection title="Advanced settings">
          <div>Advanced field</div>
        </ModalFormSection>
      </>,
    );

    expect(screen.getByRole("heading", { level: 3, name: "Basic settings" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 3, name: "Advanced settings" })).toBeInTheDocument();
    expect(screen.getAllByRole("heading", { level: 3 })).toHaveLength(2);
  });

  it("renders auxiliary, non-input content inside the section subtree", () => {
    render(
      <ModalFormSection title="Connection check">
        <div data-testid="input-field">Input</div>
        <div data-testid="auxiliary-content">Test connection button/status</div>
      </ModalFormSection>,
    );

    const section = screen.getByRole("heading", { level: 3 }).closest("div")?.parentElement;
    expect(section).toContainElement(screen.getByTestId("input-field"));
    expect(section).toContainElement(screen.getByTestId("auxiliary-content"));
  });
});

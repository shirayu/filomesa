import { render, screen } from "@testing-library/react";
import { useForm } from "react-hook-form";
import { describe, expect, it, vi } from "vitest";
import {
  DetailModalTemplate,
  FormModalTemplate,
  ModalActions,
  ModalFormBody,
  ModalFormSection,
} from "@/components/layout/modal-templates";
import { FormField } from "@/components/ui/form-field";
import { ROUTES } from "@/constants/routes.gen";

describe("modal templates", () => {
  it("propagates route category tone to titled form sections", () => {
    render(
      <FormModalTemplate open onOpenChange={vi.fn()} route={ROUTES.ADMIN_PROVIDERS} title="Edit Provider">
        <ModalFormBody>
          <ModalFormSection title="Provider configuration">
            <div>Fields</div>
          </ModalFormSection>
        </ModalFormBody>
      </FormModalTemplate>,
    );

    expect(screen.getByRole("heading", { level: 3, name: "Provider configuration" })).toHaveClass("bg-violet-50");
  });

  it("keeps the page FormField spacing outside a modal body", () => {
    // biome-ignore lint/correctness/noComponentHookFactories: This component is scoped to one test fixture.
    function PageFieldHarness() {
      const { control } = useForm<{ name: string }>({ defaultValues: { name: "" } });
      return <FormField control={control} name="name" type="text" label="Name" description="Help text" />;
    }

    render(<PageFieldHarness />);

    expect(screen.getByLabelText("Name").parentElement).toHaveClass("space-y-2");
  });

  it("keeps the body as the scroll owner and renders footer actions in a separate slot", () => {
    render(
      <DetailModalTemplate
        open
        onOpenChange={vi.fn()}
        category="chat"
        title="Details"
        footer={<ModalActions primary={{ label: "Confirm", onClick: vi.fn() }} />}
      >
        <div>Long body</div>
      </DetailModalTemplate>,
    );

    const body = screen.getByTestId("modal-body");
    const footer = screen.getByTestId("modal-footer");

    expect(body).toHaveClass("min-h-0", "flex-auto", "overflow-y-auto", "pb-px");
    expect(screen.getByRole("dialog")).toHaveClass("flex", "flex-col", "h-fit");
    expect(footer).toHaveClass("shrink-0");
    expect(footer).toContainElement(screen.getByRole("button", { name: "Confirm" }));
    expect(body).not.toContainElement(screen.getByRole("button", { name: "Confirm" }));
  });
});

import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useForm } from "react-hook-form";
import { describe, expect, it, vi } from "vitest";
import { render } from "@/test/utils/test-utils";
import { FormField, TypedFormControl } from "./form-field";

interface NumberFormValues {
  amount: number | undefined;
}

interface NullableNumberFormValues {
  amount: number | null;
}

function NumberFormFieldHarness({ onSubmit }: { onSubmit: (values: NumberFormValues) => void }) {
  const { control, handleSubmit } = useForm<NumberFormValues>({ defaultValues: { amount: 10 } });
  return (
    <form onSubmit={handleSubmit(onSubmit)}>
      <FormField control={control} name="amount" label="Amount" type="number" />
      <button type="submit">Submit</button>
    </form>
  );
}

function NullableNumberControlHarness() {
  const { control } = useForm<NullableNumberFormValues>({ defaultValues: { amount: null } });
  return <TypedFormControl control={control} name="amount" type="number" min={1} step={1} />;
}

describe("FormField type=number", () => {
  it("submits the field value as a number, not a string, after editing", async () => {
    const user = userEvent.setup();
    const handleSubmit = vi.fn();
    render(<NumberFormFieldHarness onSubmit={handleSubmit} />);

    const input = screen.getByLabelText("Amount");
    await user.click(input);
    await user.keyboard("{Control>}a{/Control}42");
    await user.click(screen.getByRole("button", { name: "Submit" }));

    expect(handleSubmit).toHaveBeenCalledWith({ amount: 42 }, expect.anything());
    expect(typeof handleSubmit.mock.calls[0][0].amount).toBe("number");
  });

  it("marks edited typed controls with the shared dirty contract", async () => {
    const user = userEvent.setup();
    render(<NumberFormFieldHarness onSubmit={vi.fn()} />);

    const input = screen.getByLabelText("Amount");
    await user.clear(input);
    await user.type(input, "12");

    expect(input).toHaveAttribute("data-dirty", "true");
  });

  it("renders nullable values as an empty input and forwards numeric bounds", () => {
    render(<NullableNumberControlHarness />);

    const input = screen.getByRole("spinbutton");
    expect(input).toHaveValue(null);
    expect(input).toHaveAttribute("min", "1");
    expect(input).toHaveAttribute("step", "1");
  });
});

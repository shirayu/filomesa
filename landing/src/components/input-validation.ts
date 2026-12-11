// Visual invalid styling is owned by InputField through aria-invalid variants.
export function setInputInvalid(input: HTMLInputElement, invalid: boolean): void {
  input.setAttribute("aria-invalid", String(invalid));
}

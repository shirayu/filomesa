import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { render } from "@/test/utils/test-utils";
import { requireHtmlInputElement } from "@/test/utils/typed-test-fixtures";
import { ApiKeySuccessDialog } from "./ApiKeySuccessDialog";

const { handleErrorMock, handleSuccessMock, copyToClipboardMock } = vi.hoisted(() => ({
  handleErrorMock: vi.fn(),
  handleSuccessMock: vi.fn(),
  copyToClipboardMock: vi.fn(),
}));

vi.mock("@/hooks/api/useApiErrorHandler", () => ({
  useApiErrorHandler: () => ({ handleError: handleErrorMock, handleSuccess: handleSuccessMock }),
}));

vi.mock("@/utils/clipboard", () => ({ copyToClipboard: copyToClipboardMock }));

describe("ApiKeySuccessDialog", () => {
  it("reports copy failures without showing the success notification", async () => {
    const user = userEvent.setup();
    const failure = new Error("Clipboard copy failed");
    copyToClipboardMock.mockRejectedValueOnce(failure);

    render(<ApiKeySuccessDialog open={true} onClose={() => {}} apiKey="sk-test-secret-key" />);

    await user.click(screen.getByRole("button", { name: "Copy" }));

    await waitFor(() => {
      expect(handleErrorMock).toHaveBeenCalledWith(failure, "Failed to copy API key");
    });
    expect(handleSuccessMock).not.toHaveBeenCalled();
  });

  it("keeps the raw API key in the input while masking it visually", async () => {
    const user = userEvent.setup();
    const apiKey = "sk-test-secret-key";

    render(<ApiKeySuccessDialog open={true} onClose={() => {}} apiKey={apiKey} />);

    const input = requireHtmlInputElement(screen.getByDisplayValue(apiKey));
    expect(input.type).toBe("password");
    expect(input.value).toBe(apiKey);

    await user.click(screen.getByRole("button", { name: "Show API Key" }));

    expect(input.type).toBe("text");
    expect(input.value).toBe(apiKey);

    const copyButton = screen.getByRole("button", { name: "Copy" });
    expect(copyButton).toHaveAttribute("title", "Copy");
    expect(copyButton).not.toHaveClass("border");
  });
});

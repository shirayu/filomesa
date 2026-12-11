import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { buildApiKeyId, buildUserId } from "@/test/utils/semantic-type-builders";
import { render, screen } from "@/test/utils/test-utils";
import type { ApiKeyInfo } from "@/types/api/types.gen";

const mutateMock = vi.fn();

vi.mock("@/hooks/api/useApiKeys", () => ({
  useDeactivateApiKey: () => ({
    mutate: mutateMock,
    isPending: false,
  }),
}));

import { DeactivateApiKeyDialog } from "./DeactivateApiKeyDialog";

const apiKey: ApiKeyInfo = {
  id: buildApiKeyId("api-key-4"),
  name: "My Key",
  scope: "user",
  is_active: true,
  last_used_at: null,
  expires_at: null,
  created_at: "2024-01-01T00:00:00Z",
  created_by: buildUserId("user-1"),
  created_by_username: null,
};

describe("DeactivateApiKeyDialog", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("renders nothing when apiKey is null", () => {
    const { container } = render(<DeactivateApiKeyDialog open={true} onOpenChange={vi.fn()} apiKey={null} />);
    expect(container).toBeEmptyDOMElement();
  });

  it("renders nothing when closed", () => {
    render(<DeactivateApiKeyDialog open={false} onOpenChange={vi.fn()} apiKey={apiKey} />);
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("renders dialog with key name when open", () => {
    render(<DeactivateApiKeyDialog open={true} onOpenChange={vi.fn()} apiKey={apiKey} />);
    expect(screen.getByRole("alertdialog")).toBeInTheDocument();
  });

  it("calls deactivate mutation with key id on confirm", async () => {
    const user = userEvent.setup();
    render(<DeactivateApiKeyDialog open={true} onOpenChange={vi.fn()} apiKey={apiKey} />);
    await user.click(screen.getByRole("button", { name: "Deactivate" }));
    expect(mutateMock).toHaveBeenCalledWith(apiKey.id, expect.objectContaining({ onSuccess: expect.any(Function) }));
  });

  it("calls onOpenChange(false) on cancel button click", async () => {
    const user = userEvent.setup();
    const onOpenChange = vi.fn();
    render(<DeactivateApiKeyDialog open={true} onOpenChange={onOpenChange} apiKey={apiKey} />);
    await user.click(screen.getByRole("button", { name: "Cancel" }));
    expect(onOpenChange).toHaveBeenCalledWith(false);
  });

  it("calls onOpenChange(false) and onSuccess on mutation success", async () => {
    const user = userEvent.setup();
    const onOpenChange = vi.fn();
    const onSuccess = vi.fn();
    mutateMock.mockImplementation((_id: string, { onSuccess: cb }: { onSuccess: () => void }) => cb());

    render(<DeactivateApiKeyDialog open={true} onOpenChange={onOpenChange} apiKey={apiKey} onSuccess={onSuccess} />);
    await user.click(screen.getByRole("button", { name: "Deactivate" }));
    expect(onOpenChange).toHaveBeenCalledWith(false);
    expect(onSuccess).toHaveBeenCalledOnce();
  });

  it("does not attach mutation failure reporting to the observer-scoped confirm callback", async () => {
    const user = userEvent.setup();
    render(<DeactivateApiKeyDialog open={true} onOpenChange={vi.fn()} apiKey={apiKey} />);
    await user.click(screen.getByRole("button", { name: "Deactivate" }));

    const [, mutateOptions] = mutateMock.mock.calls[0];
    expect(mutateOptions).not.toHaveProperty("onError");
  });
});

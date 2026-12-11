import { toast } from "sonner";
import { describe, expect, it, vi } from "vitest";
import { EXTERNAL_API_ERROR_CODE } from "@/types/api/contracts.gen";
import type { NotificationEvent } from "@/types/notifications";
import { sonnerAdapter } from "./sonnerAdapter";

vi.mock("sonner", () => ({
  toast: {
    success: vi.fn(),
    error: vi.fn(),
    warning: vi.fn(),
    info: vi.fn(),
  },
}));

const baseEvent: NotificationEvent = {
  id: "id-1",
  kind: "operation-failure",
  level: "error",
  source: "api",
  message: "Something failed",
  error: { retryable: false },
  createdAt: 0,
};

describe("sonnerAdapter", () => {
  it("keeps operation detail/context out of the toast description", () => {
    sonnerAdapter.show({
      ...baseEvent,
      error: {
        code: EXTERNAL_API_ERROR_CODE.OPENAI_ERROR,
        reason: "Provider rejected the request",
      },
      details: { detail: "Bad request", context: { status_code: 400 } },
    });

    expect(toast.error).toHaveBeenCalledWith(
      "Something failed",
      expect.objectContaining({ description: undefined, duration: 10_000 }),
    );
  });

  it("uses a 10 second duration for warning toasts", () => {
    sonnerAdapter.show({
      ...baseEvent,
      kind: "background-degradation",
      level: "warning",
      error: undefined,
      details: { detail: "safe detail" },
    });

    expect(toast.warning).toHaveBeenCalledWith(
      "Something failed",
      expect.objectContaining({
        duration: 10_000,
      }),
    );
  });

  it("passes no description when the event has no error detail", () => {
    sonnerAdapter.show(baseEvent);

    expect(toast.error).toHaveBeenCalledWith("Something failed", expect.objectContaining({ description: undefined }));
  });
});

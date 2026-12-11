import { act, renderHook, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { parseWorkflowId } from "@/types/semantic-types.gen";
import { toWorkflowMini62Id } from "@/utils/workflowMini62Id";
import { useChatUrlParams } from "./useChatUrlParams";

let searchParamsState = "";
const setSearchParams = vi.fn((nextParams: URLSearchParams, _options?: { replace?: boolean }) => {
  searchParamsState = nextParams.toString();
});

vi.mock("react-router", () => ({
  useLocation: () => ({ pathname: window.location.pathname }),
  useSearchParams: () => [new URLSearchParams(searchParamsState), setSearchParams],
}));

describe("useChatUrlParams helpers", () => {
  const workflowUuid = "00000000-0000-4000-8000-000000000001";
  const workflowMini62Id = toWorkflowMini62Id(parseWorkflowId(workflowUuid));

  describe("useChatUrlParams hook", () => {
    beforeEach(() => {
      setSearchParams.mockClear();
      searchParamsState = "model=model-a";
    });

    it("does not update on equivalent merge", () => {
      const { result } = renderHook(() => useChatUrlParams());

      act(() => {
        result.current.mergeChatParams({ model: "model-a" });
      });

      expect(setSearchParams).not.toHaveBeenCalled();
    });

    it("updates when merging a new model", async () => {
      const { result } = renderHook(() => useChatUrlParams());

      act(() => {
        result.current.mergeChatParams({ model: "model-b" });
      });

      await waitFor(() => {
        expect(setSearchParams).toHaveBeenCalledTimes(1);
      });
    });

    it("ignores a merge that resolves after the hook has unmounted", () => {
      // A model/workflow fetch can resolve after the user has already navigated
      // away from the chat route. useNavigate() resolves relative targets against
      // this hook's owning route, so firing setSearchParams post-unmount would
      // push the URL back onto /chat and clobber the navigation already in flight.
      const { result, unmount } = renderHook(() => useChatUrlParams());
      const mergeChatParams = result.current.mergeChatParams;

      unmount();

      act(() => {
        mergeChatParams({ model: "model-b" });
      });

      expect(setSearchParams).not.toHaveBeenCalled();
    });

    it("can clear workflow query", async () => {
      searchParamsState = `model=model-a&workflow=${workflowMini62Id}`;
      const { result } = renderHook(() => useChatUrlParams());

      act(() => {
        result.current.clearChatParams(["workflow"]);
      });

      await waitFor(() => {
        expect(setSearchParams).toHaveBeenCalledTimes(1);
      });

      const lastCall = setSearchParams.mock.calls[0];
      expect(lastCall[0].get("workflow")).toBeNull();
      expect(lastCall[0].get("model")).toBe("model-a");
    });

    it("can clear messageId query after a jump", async () => {
      searchParamsState = "model=model-a&messageId=message-a";
      const { result } = renderHook(() => useChatUrlParams());

      expect(result.current.params.messageId).toBe("message-a");

      act(() => {
        result.current.clearChatParams(["messageId"]);
      });

      await waitFor(() => {
        expect(setSearchParams).toHaveBeenCalledTimes(1);
      });

      const lastCall = setSearchParams.mock.calls[0];
      expect(lastCall[0].get("messageId")).toBeNull();
      expect(lastCall[0].get("model")).toBe("model-a");
    });

    it("decodes workflow query to UUID", () => {
      searchParamsState = `model=model-a&workflow=${workflowMini62Id}`;
      const { result } = renderHook(() => useChatUrlParams());
      expect(result.current.params.workflow).toBe(workflowUuid);
    });

    it("normalizes UUID workflow query to Mini62ID", async () => {
      searchParamsState = `model=model-a&workflow=${workflowUuid}`;
      renderHook(() => useChatUrlParams());

      await waitFor(() => {
        expect(setSearchParams).toHaveBeenCalledTimes(1);
      });

      const lastCall = setSearchParams.mock.calls[0];
      expect(lastCall[0].get("workflow")).toBe(workflowMini62Id);
      expect(lastCall[1]).toEqual({ replace: true });
    });
  });
});

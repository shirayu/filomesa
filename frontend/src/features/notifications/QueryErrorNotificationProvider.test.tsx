import { QueryClient, QueryClientProvider, useQuery } from "@tanstack/react-query";
import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react/pure";
import type { ReactNode } from "react";
import { I18nextProvider } from "react-i18next";
import { toast } from "sonner";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { type ApiMutationFailurePolicy, useApiMutation } from "@/hooks/api/useApiMutation";
import { type ApiQueryFailurePolicy, useApiQuery } from "@/hooks/api/useApiQuery";
import i18n from "@/lib/i18n";
import { CLIENT_ERROR_CODE, ClientCodedError } from "@/types/errors";
import { NotificationProvider, useNotificationHistory } from "./NotificationProvider";
import { QueryErrorNotificationProvider } from "./QueryErrorNotificationProvider";

vi.mock("sonner", () => ({
  toast: {
    success: vi.fn(),
    error: vi.fn(),
    warning: vi.fn(),
    info: vi.fn(),
  },
}));

const createWrapper = (queryClient: QueryClient) => {
  return ({ children }: { children: ReactNode }) => (
    <I18nextProvider i18n={i18n}>
      <QueryClientProvider client={queryClient}>
        <NotificationProvider>
          <QueryErrorNotificationProvider>{children}</QueryErrorNotificationProvider>
        </NotificationProvider>
      </QueryClientProvider>
    </I18nextProvider>
  );
};

const HistoryProbe = () => {
  const history = useNotificationHistory();
  return (
    <output data-testid="history">
      {history.map((item) => `${item.source}:${item.message}:${item.details?.detail ?? ""}`).join("|")}
    </output>
  );
};

const QueryHarness = ({
  queryFn,
  queryKey,
  failurePolicy,
  meta,
  retry,
}: {
  queryFn: () => Promise<string>;
  queryKey: readonly unknown[];
  failurePolicy: ApiQueryFailurePolicy;
  meta?: Record<string, unknown>;
  retry?: boolean;
}) => {
  const query = useApiQuery({
    queryKey,
    queryFn,
    failurePolicy,
    authRecoveryPolicy: { mode: "authenticated-only" },
    meta,
    retry,
  });
  return <div data-testid="query-status">{query.status}</div>;
};

const RawMetaQueryHarness = ({
  queryFn,
  queryKey,
  meta,
}: {
  queryFn: () => Promise<string>;
  queryKey: readonly unknown[];
  meta: Record<string, unknown>;
}) => {
  const query = useQuery({ queryKey, queryFn, meta, retry: false });
  return <div data-testid="query-status">{query.status}</div>;
};

const MutationHarness = ({
  mutationFn,
  failurePolicy,
  hookOnError,
}: {
  mutationFn: (value: string) => Promise<string>;
  failurePolicy: ApiMutationFailurePolicy;
  hookOnError?: (error: Error) => void;
}) => {
  const mutation = useApiMutation<string, Error, string>({
    mutationKey: ["mutation-harness"],
    mutationFn,
    failurePolicy,
    authRecoveryPolicy: { mode: "authenticated-only" },
    onError: hookOnError,
  });
  return (
    <>
      <button type="button" onClick={() => mutation.mutate("payload")}>
        run
      </button>
      <div data-testid="mutation-status">{mutation.status}</div>
    </>
  );
};

describe("QueryErrorNotificationProvider", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  afterEach(() => {
    cleanup();
  });

  it("records unhandled query errors in notification history", async () => {
    const queryClient = new QueryClient();
    const queryFn = vi.fn().mockRejectedValue({ status: 404, message: "missing item" });

    render(
      <>
        <QueryHarness
          queryKey={["query-error"]}
          queryFn={queryFn}
          failurePolicy={{
            kind: "notify",
            source: "settings",
            operationMessage: "Failed to load settings.",
          }}
        />
        <HistoryProbe />
      </>,
      { wrapper: createWrapper(queryClient) },
    );

    await screen.findByText("error");
    await waitFor(() => expect(screen.getByTestId("history")).toHaveTextContent("settings:Failed to load settings.:"));
    expect(screen.getByTestId("history")).not.toHaveTextContent("missing item");
    expect(toast.error).toHaveBeenCalledTimes(1);
    expect(toast.error).toHaveBeenCalledWith("Failed to load settings.", expect.anything());
  });

  it("notifies only after the final query retry failure", async () => {
    const queryClient = new QueryClient();
    const queryFn = vi.fn().mockRejectedValue({ status: 500, message: "server down" });

    render(
      <>
        <QueryHarness
          queryKey={["retry-query-error"]}
          queryFn={queryFn}
          failurePolicy={{ kind: "notify", source: "api", operationMessage: "Failed after retry." }}
        />
        <HistoryProbe />
      </>,
      { wrapper: createWrapper(queryClient) },
    );

    await waitFor(() => expect(queryFn).toHaveBeenCalledTimes(2), { timeout: 3000 });
    await screen.findByText("error");
    await waitFor(() => expect(toast.error).toHaveBeenCalledTimes(1));
  });

  it.each([
    ["opts in", "client-coded" as const, "The title generator did not return a title. Please try again."],
    ["does not opt in", undefined, "Failed to load chat."],
  ])(
    "uses the recognized client code translation as the toast message only when the query %s",
    async (_label, reasonSpecificOperationMessage, expectedMessage) => {
      const queryClient = new QueryClient();
      const error = new ClientCodedError(CLIENT_ERROR_CODE.TITLE_GENERATION_EMPTY_RESULT);
      const queryFn = vi.fn().mockRejectedValue(error);

      render(
        <>
          <QueryHarness
            queryKey={["opt-in-query-error", String(reasonSpecificOperationMessage)]}
            queryFn={queryFn}
            failurePolicy={{
              kind: "notify",
              source: "chat",
              operationMessage: "Failed to load chat.",
              reasonSpecificOperationMessage,
            }}
            retry={false}
          />
          <HistoryProbe />
        </>,
        { wrapper: createWrapper(queryClient) },
      );

      await screen.findByText("error");
      await waitFor(() => expect(toast.error).toHaveBeenCalledWith(expectedMessage, expect.anything()));
      expect(screen.getByTestId("history")).toHaveTextContent(`chat:${expectedMessage}:`);
    },
  );

  it("fails closed and does not notify when query metadata carries an unknown opt-in value", async () => {
    const queryClient = new QueryClient();
    const error = new ClientCodedError(CLIENT_ERROR_CODE.TITLE_GENERATION_EMPTY_RESULT);
    const queryFn = vi.fn().mockRejectedValue(error);

    render(
      <>
        <RawMetaQueryHarness
          queryKey={["unknown-opt-in-query-error"]}
          queryFn={queryFn}
          meta={{
            notificationPolicy: "notify",
            notificationSource: "chat",
            notificationOperationMessage: "Failed to load chat.",
            notificationReasonSpecificOperationMessage: "unknown-value",
          }}
        />
        <HistoryProbe />
      </>,
      { wrapper: createWrapper(queryClient) },
    );

    await screen.findByText("error");
    expect(toast.error).not.toHaveBeenCalled();
    expect(screen.getByTestId("history")).toBeEmptyDOMElement();
  });

  it("reports a mutation locally once and marks the global bridge as handled", async () => {
    const queryClient = new QueryClient();
    const mutationFn = vi.fn().mockRejectedValue({
      message: "secret-like-client-message",
      detail: "secret-like-client-detail",
      cause: "secret-like-client-cause",
    });

    render(
      <>
        <MutationHarness
          mutationFn={mutationFn}
          failurePolicy={{
            kind: "report",
            source: "settings",
            operationMessage: "Failed to save settings.",
            dedupeScope: "settings-save",
          }}
        />
        <HistoryProbe />
      </>,
      { wrapper: createWrapper(queryClient) },
    );

    await act(async () => {
      fireEvent.click(screen.getByRole("button", { name: "run" }));
    });

    await screen.findByText("error");
    await waitFor(() => expect(toast.error).toHaveBeenCalledTimes(1));
    expect(screen.getByTestId("history")).toHaveTextContent("settings:Failed to save settings.:");
    expect(screen.getByTestId("history")).not.toHaveTextContent("secret-like-client");
    expect(toast.error).toHaveBeenCalledWith("Failed to save settings.", expect.anything());
  });

  it.each([
    ["opts in", "client-coded" as const, "The title generator did not return a title. Please try again."],
    ["does not opt in", undefined, "Couldn't generate a title."],
  ])(
    "uses the recognized client code translation as the toast message only when the mutation %s",
    async (_label, reasonSpecificOperationMessage, expectedMessage) => {
      const queryClient = new QueryClient();
      const error = new ClientCodedError(CLIENT_ERROR_CODE.TITLE_GENERATION_EMPTY_RESULT);
      const mutationFn = vi.fn().mockRejectedValue(error);

      render(
        <>
          <MutationHarness
            mutationFn={mutationFn}
            failurePolicy={{
              kind: "report",
              source: "chat",
              operationMessage: "Couldn't generate a title.",
              dedupeScope: "chat-title-generate",
              reasonSpecificOperationMessage,
            }}
          />
          <HistoryProbe />
        </>,
        { wrapper: createWrapper(queryClient) },
      );

      await act(async () => {
        fireEvent.click(screen.getByRole("button", { name: "run" }));
      });

      await screen.findByText("error");
      await waitFor(() => expect(toast.error).toHaveBeenCalledWith(expectedMessage, expect.anything()));
      expect(screen.getByTestId("history")).toHaveTextContent(`chat:${expectedMessage}:`);
    },
  );

  it("keeps the local mutation report when only the feature observer unmounts", async () => {
    const queryClient = new QueryClient();
    let rejectMutation: (error: Error) => void = () => undefined;
    const mutationFn = vi.fn(
      () =>
        new Promise<string>((_resolve, reject) => {
          rejectMutation = reject;
        }),
    );
    const failurePolicy = {
      kind: "report",
      source: "settings",
      operationMessage: "Failed to save settings.",
      dedupeScope: "settings-save",
    } as const;

    const view = render(
      <>
        <MutationHarness mutationFn={mutationFn} failurePolicy={failurePolicy} />
        <HistoryProbe />
      </>,
      { wrapper: createWrapper(queryClient) },
    );

    fireEvent.click(screen.getByRole("button", { name: "run" }));
    await waitFor(() => expect(mutationFn).toHaveBeenCalledOnce());
    view.rerender(<HistoryProbe />);

    await act(async () => rejectMutation(new Error("observer-unmounted failure")));

    await waitFor(() => expect(toast.error).toHaveBeenCalledTimes(1));
    expect(screen.getByTestId("history")).toHaveTextContent("settings:Failed to save settings.:");
  });

  it("keeps a handled hook-level owner when only the feature observer unmounts", async () => {
    const queryClient = new QueryClient();
    const hookOnError = vi.fn();
    let rejectMutation: (error: Error) => void = () => undefined;
    const mutationFn = vi.fn(
      () =>
        new Promise<string>((_resolve, reject) => {
          rejectMutation = reject;
        }),
    );

    const view = render(
      <>
        <MutationHarness mutationFn={mutationFn} failurePolicy={{ kind: "handled" }} hookOnError={hookOnError} />
        <HistoryProbe />
      </>,
      { wrapper: createWrapper(queryClient) },
    );

    fireEvent.click(screen.getByRole("button", { name: "run" }));
    await waitFor(() => expect(mutationFn).toHaveBeenCalledOnce());
    view.rerender(<HistoryProbe />);

    const error = new Error("observer-unmounted handled failure");
    await act(async () => rejectMutation(error));

    await waitFor(() => expect(hookOnError).toHaveBeenCalledWith(error, "payload", undefined, undefined));
    expect(toast.error).not.toHaveBeenCalled();
    expect(screen.getByTestId("history")).toBeEmptyDOMElement();
  });

  it("does not notify for queries that opt out with a silent policy", async () => {
    const queryClient = new QueryClient();
    const queryFn = vi.fn().mockRejectedValue({ status: 401, message: "unauthenticated" });

    render(
      <>
        <QueryHarness queryKey={["silent-query-error"]} queryFn={queryFn} failurePolicy={{ kind: "silent" }} />
        <HistoryProbe />
      </>,
      { wrapper: createWrapper(queryClient) },
    );

    await screen.findByText("error");
    expect(toast.error).not.toHaveBeenCalled();
    expect(screen.getByTestId("history")).toBeEmptyDOMElement();
  });

  it("does not notify for queries that opt out with a handled policy", async () => {
    const queryClient = new QueryClient();
    const queryFn = vi.fn().mockRejectedValue({ status: 404, message: "handled inline" });

    render(
      <>
        <QueryHarness queryKey={["handled-query-error"]} queryFn={queryFn} failurePolicy={{ kind: "handled" }} />
        <HistoryProbe />
      </>,
      { wrapper: createWrapper(queryClient) },
    );

    await screen.findByText("error");
    expect(toast.error).not.toHaveBeenCalled();
    expect(screen.getByTestId("history")).toHaveTextContent("");
  });

  it("does not notify when a session read confirms the session is gone", async () => {
    const queryClient = new QueryClient();
    const queryFn = vi.fn().mockRejectedValue({ status: 404, error_code: "error.chat.sessionNotFound" });

    render(
      <>
        <QueryHarness
          queryKey={["chat", "history", "session-1"]}
          queryFn={queryFn}
          failurePolicy={{ kind: "notify", source: "chat", operationMessage: "Failed to load chat." }}
          meta={{ sessionReadErrorPolicy: "depart" }}
        />
        <HistoryProbe />
      </>,
      { wrapper: createWrapper(queryClient) },
    );

    await screen.findByText("error");
    expect(toast.error).not.toHaveBeenCalled();
    expect(screen.getByTestId("history")).toHaveTextContent("");
  });

  it("applies the explicit query policy when a session read fails for another reason", async () => {
    const queryClient = new QueryClient();
    const queryFn = vi.fn().mockRejectedValue({
      status: 500,
      message: "secret-like-client-message",
      detail: "secret-like-client-detail",
      cause: "secret-like-client-cause",
    });

    render(
      <>
        <QueryHarness
          queryKey={["chat", "history", "session-1"]}
          queryFn={queryFn}
          failurePolicy={{ kind: "notify", source: "chat", operationMessage: "Failed to load chat." }}
          meta={{ sessionReadErrorPolicy: "depart" }}
        />
        <HistoryProbe />
      </>,
      { wrapper: createWrapper(queryClient) },
    );

    await screen.findByText("error", undefined, { timeout: 3000 });
    await waitFor(() => expect(toast.error).toHaveBeenCalledTimes(1));
    expect(screen.getByTestId("history")).toHaveTextContent("chat:Failed to load chat.:");
    expect(screen.getByTestId("history")).not.toHaveTextContent("secret-like-client");
    expect(toast.error).toHaveBeenCalledWith("Failed to load chat.", expect.anything());
  });

  it.each(["handled", "silent"] as const)("does not notify for a mutation with a %s policy", async (kind) => {
    const queryClient = new QueryClient();
    const mutationFn = vi.fn().mockRejectedValue(new Error(`${kind} mutation failure`));

    render(
      <>
        <MutationHarness mutationFn={mutationFn} failurePolicy={{ kind }} />
        <HistoryProbe />
      </>,
      { wrapper: createWrapper(queryClient) },
    );

    await act(async () => {
      fireEvent.click(screen.getByRole("button", { name: "run" }));
    });

    await screen.findByText("error");
    expect(screen.getByTestId("history")).toHaveTextContent("");
    expect(toast.error).not.toHaveBeenCalled();
  });
});

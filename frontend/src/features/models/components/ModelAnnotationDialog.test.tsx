import { fireEvent, render, screen } from "@testing-library/react";
import { act } from "react";
import { MemoryRouter } from "react-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { buildErrorId } from "@/test/utils/semantic-type-builders";
import type { ErrorResponse } from "@/types/api/types.gen";
import {
  trustedModelAnnotationKey,
  trustedModelLabelGroupId,
  trustedModelLabelId,
  trustedProviderId,
} from "@/types/semantic-types.gen";
import { ModelAnnotationPopover } from "./ModelAnnotationDialog";

vi.mock("react-i18next", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-i18next")>()),
  useTranslation: () => ({
    t: (key: string) => key,
  }),
}));

vi.mock("@/components/ui/popover", () => ({
  Popover: ({ children }: { children: React.ReactNode }) => <div>{children}</div>,
  PopoverTrigger: ({ children }: { children: React.ReactNode }) => <div>{children}</div>,
  PopoverContent: ({ children }: { children: React.ReactNode }) => <div>{children}</div>,
}));

vi.mock("@/hooks/api/useProviderStatus", () => ({
  useProviderStatus: () => ({ data: undefined, isLoading: false, isFetching: false, error: null, refetch: vi.fn() }),
}));

const fastLabelId = trustedModelLabelId("ml_fast01");
const draftLabelId = trustedModelLabelId("ml_draft1");
const speedGroupId = trustedModelLabelGroupId("mlg_speed1");
const labelDefinitions = [
  { label_id: fastLabelId, name: "Fast", icon: "F", group_id: speedGroupId },
  { label_id: draftLabelId, name: "Draft" },
];

const withRouter = (children: React.ReactNode) => <MemoryRouter>{children}</MemoryRouter>;

type PopoverProps = React.ComponentProps<typeof ModelAnnotationPopover>;

const renderPopover = (overrides?: {
  subject?: Partial<PopoverProps["subject"]>;
  persistence?: Partial<PopoverProps["persistence"]>;
}) =>
  render(
    withRouter(
      <ModelAnnotationPopover
        open
        onOpenChange={() => undefined}
        subject={{
          modelId: "model-1",
          modelName: "Model 1",
          currentPreference: { notes: "", label_ids: [], favorite: false },
          labelDefinitions,
          ...overrides?.subject,
        }}
        persistence={{
          onSave: async () => undefined,
          ...overrides?.persistence,
        }}
      >
        <span>trigger</span>
      </ModelAnnotationPopover>,
    ),
  );

const advanceTimers = async (ms: number) => {
  await act(async () => {
    await vi.advanceTimersByTimeAsync(ms);
  });
};

const flushMicrotasks = async () => {
  await act(async () => {
    await Promise.resolve();
  });
};

describe("ModelAnnotationPopover", () => {
  beforeEach(() => {
    vi.useFakeTimers();
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it("auto-saves annotation changes and resets status after delay", async () => {
    const onSave = vi.fn().mockResolvedValue(undefined);
    renderPopover({ persistence: { onSave } });

    fireEvent.change(screen.getByPlaceholderText("models.annotation.aliasPlaceholder"), {
      target: { value: "Daily driver" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Fast" }));
    fireEvent.click(screen.getByLabelText("models.annotation.favorite"));
    fireEvent.change(screen.getByPlaceholderText("models.annotation.notesPlaceholder"), {
      target: { value: "Updated notes" },
    });

    await advanceTimers(600);

    expect(onSave).toHaveBeenCalledWith({
      alias: "Daily driver",
      notes: "Updated notes",
      label_ids: [fastLabelId],
      favorite: true,
    });

    expect(screen.getByText("models.annotation.savedStatus")).toBeInTheDocument();

    await advanceTimers(2000);

    expect(screen.queryByText("models.annotation.savedStatus")).not.toBeInTheDocument();
  });

  it("opens the label manager in a new tab", () => {
    renderPopover();

    const manageLabelsLink = screen.getByRole("link", { name: "models.annotation.manageLabels" });
    expect(manageLabelsLink).toHaveAttribute("href", "/models/labels");
    expect(manageLabelsLink).toHaveAttribute("target", "_blank");
    expect(manageLabelsLink).toHaveAttribute("rel", "noopener noreferrer");
  });

  it("shows the favorite control as an icon without visible text", () => {
    renderPopover();

    expect(screen.getByLabelText("models.annotation.favorite")).toBeInTheDocument();
    expect(screen.queryByText("models.annotation.favorite")).not.toBeInTheDocument();
  });

  it("opens provider details in a new tab from the provider info label", () => {
    renderPopover({
      subject: {
        model: {
          providerId: trustedProviderId("llama-swap"),
          providerNames: ["Llama Swap"],
          providerTypes: ["llama_swap"],
          modelFamily: null,
          estimatedVramBytes: null,
          fileSizeBytes: null,
          capabilities: undefined,
        },
      },
    });

    const providerDetailsLink = screen.getByRole("link", { name: "models.details.providerResourcesDetails" });
    expect(providerDetailsLink).toHaveAttribute("href", "/providers/llama-swap");
    expect(providerDetailsLink).toHaveAttribute("target", "_blank");
    expect(providerDetailsLink).toHaveAttribute("rel", "noopener noreferrer");
    expect(screen.getByRole("button", { name: "models.details.refreshProviderInfo" })).toBeInTheDocument();
  });

  it("reloads label definitions from the reload button and reports failures", async () => {
    const onReloadLabelDefinitions = vi.fn().mockRejectedValueOnce(new Error("boom")).mockResolvedValueOnce(undefined);
    renderPopover({ persistence: { onReloadLabelDefinitions } });

    const reloadButton = screen.getByRole("button", { name: "models.annotation.reloadLabels" });
    fireEvent.click(reloadButton);
    await flushMicrotasks();

    expect(onReloadLabelDefinitions).toHaveBeenCalledTimes(1);
    expect(screen.getByText("models.annotation.reloadLabelsFailed")).toBeInTheDocument();

    fireEvent.click(reloadButton);
    await flushMicrotasks();

    expect(onReloadLabelDefinitions).toHaveBeenCalledTimes(2);
    expect(screen.queryByText("models.annotation.reloadLabelsFailed")).not.toBeInTheDocument();
  });

  it("shows generated ErrorResponse detail when auto-save fails", async () => {
    const errorResponse: ErrorResponse = {
      detail: "label ids are invalid",
      error_id: buildErrorId(),
      error_code: "error.validation.fieldInvalid",
      category: "validation",
      workflow_error_policy: null,
    };
    const onSave = vi.fn().mockRejectedValueOnce(errorResponse).mockResolvedValueOnce(undefined);
    const consoleErrorSpy = vi.spyOn(console, "error").mockImplementation(() => undefined);

    try {
      renderPopover({ persistence: { onSave } });

      fireEvent.change(screen.getByPlaceholderText("models.annotation.notesPlaceholder"), {
        target: { value: "Broken notes" },
      });

      await advanceTimers(600);

      expect(onSave).toHaveBeenCalled();
      expect(screen.getByText("models.annotation.saveFailedStatus")).toBeInTheDocument();
      expect(screen.getByText("error.validation.fieldInvalid: label ids are invalid")).toBeInTheDocument();

      fireEvent.click(screen.getByRole("button", { name: "models.annotation.retry" }));
      await flushMicrotasks();

      expect(onSave).toHaveBeenCalledTimes(2);
      expect(onSave).toHaveBeenLastCalledWith({
        alias: null,
        notes: "Broken notes",
        label_ids: [],
        favorite: false,
      });
      expect(screen.getByText("models.annotation.savedStatus")).toBeInTheDocument();
      expect(screen.queryByText("error.validation.fieldInvalid: label ids are invalid")).not.toBeInTheDocument();
    } finally {
      consoleErrorSpy.mockRestore();
    }
  });

  it("shows saved status after a successful auto-save triggered from saving state", async () => {
    let resolveSave: (() => void) | undefined;
    const onSave = vi.fn(
      () =>
        new Promise<void>((resolve) => {
          resolveSave = resolve;
        }),
    );

    renderPopover({ persistence: { onSave } });

    fireEvent.change(screen.getByPlaceholderText("models.annotation.notesPlaceholder"), {
      target: { value: "Updated notes" },
    });

    await advanceTimers(600);

    expect(onSave).toHaveBeenCalledTimes(1);
    expect(screen.getByText("models.annotation.saving")).toBeInTheDocument();

    await act(async () => {
      resolveSave?.();
    });
    await flushMicrotasks();

    expect(screen.getByText("models.annotation.savedStatus")).toBeInTheDocument();
  });

  it("keeps newer local edits when an older saved preference refreshes from the parent", async () => {
    let resolveFirstSave: (() => void) | undefined;
    const onSave = vi
      .fn()
      .mockImplementationOnce(
        () =>
          new Promise<void>((resolve) => {
            resolveFirstSave = resolve;
          }),
      )
      .mockResolvedValue(undefined);

    const { rerender } = render(
      withRouter(
        <ModelAnnotationPopover
          open
          onOpenChange={() => undefined}
          subject={{
            modelId: "model-1",
            modelName: "Model 1",
            currentPreference: { notes: "", label_ids: [], favorite: false },
            labelDefinitions,
          }}
          persistence={{ onSave }}
        >
          <span>trigger</span>
        </ModelAnnotationPopover>,
      ),
    );

    fireEvent.change(screen.getByPlaceholderText("models.annotation.notesPlaceholder"), {
      target: { value: "a" },
    });
    await advanceTimers(600);
    expect(onSave).toHaveBeenCalledTimes(1);

    fireEvent.change(screen.getByPlaceholderText("models.annotation.notesPlaceholder"), {
      target: { value: "ab" },
    });

    await act(async () => {
      resolveFirstSave?.();
    });
    await flushMicrotasks();

    rerender(
      withRouter(
        <ModelAnnotationPopover
          open
          onOpenChange={() => undefined}
          subject={{
            modelId: "model-1",
            modelName: "Model 1",
            currentPreference: { notes: "a", label_ids: [], favorite: false },
            labelDefinitions,
          }}
          persistence={{ onSave }}
        >
          <span>trigger</span>
        </ModelAnnotationPopover>,
      ),
    );

    expect(screen.getByPlaceholderText("models.annotation.notesPlaceholder")).toHaveValue("ab");

    await advanceTimers(600);
    expect(onSave).toHaveBeenLastCalledWith({
      alias: null,
      notes: "ab",
      label_ids: [],
      favorite: false,
    });
  });

  it("flushes pending auto-save changes on unmount", async () => {
    const onSave = vi.fn().mockResolvedValue(undefined);
    const { unmount } = renderPopover({ persistence: { onSave } });

    fireEvent.change(screen.getByPlaceholderText("models.annotation.notesPlaceholder"), {
      target: { value: "Closing notes" },
    });

    unmount();
    await flushMicrotasks();

    expect(onSave).toHaveBeenCalledTimes(1);
    expect(onSave).toHaveBeenCalledWith({
      alias: null,
      notes: "Closing notes",
      label_ids: [],
      favorite: false,
    });
  });

  it("flushes pending changes to the previous model when the active model changes", async () => {
    const onSave = vi.fn().mockResolvedValue(undefined);
    const modelAKey = trustedModelAnnotationKey("mk1:model-a:aaaaaaaaaaaa");
    const modelBKey = trustedModelAnnotationKey("mk1:model-b:bbbbbbbbbbbb");
    const { rerender } = render(
      withRouter(
        <ModelAnnotationPopover
          open
          onOpenChange={() => undefined}
          subject={{
            modelId: "model-a",
            modelName: "Model A",
            currentPreference: { notes: "", label_ids: [], favorite: false },
            preferenceKey: modelAKey,
            labelDefinitions,
          }}
          persistence={{ onSave }}
        >
          <span>trigger</span>
        </ModelAnnotationPopover>,
      ),
    );

    fireEvent.change(screen.getByPlaceholderText("models.annotation.notesPlaceholder"), {
      target: { value: "Pending on model A" },
    });

    rerender(
      withRouter(
        <ModelAnnotationPopover
          open
          onOpenChange={() => undefined}
          subject={{
            modelId: "model-b",
            modelName: "Model B",
            currentPreference: { notes: "", label_ids: [], favorite: false },
            preferenceKey: modelBKey,
            labelDefinitions,
          }}
          persistence={{ onSave }}
        >
          <span>trigger</span>
        </ModelAnnotationPopover>,
      ),
    );
    await flushMicrotasks();

    expect(onSave).toHaveBeenCalledWith(
      {
        alias: null,
        notes: "Pending on model A",
        label_ids: [],
        favorite: false,
      },
      modelAKey,
    );

    await advanceTimers(600);

    expect(onSave).toHaveBeenCalledTimes(1);
  });

  it("updates label, favorite, and field state when preference changes", async () => {
    const onSave = vi.fn().mockResolvedValue(undefined);
    const { rerender } = render(
      withRouter(
        <ModelAnnotationPopover
          open
          onOpenChange={() => undefined}
          subject={{
            modelId: "model-1",
            modelName: "Model 1",
            currentPreference: { alias: "Local", notes: "saved", label_ids: [fastLabelId], favorite: false },
            labelDefinitions,
          }}
          persistence={{ onSave }}
        >
          <span>trigger</span>
        </ModelAnnotationPopover>,
      ),
    );

    expect(screen.getByDisplayValue("saved")).toBeInTheDocument();
    expect(screen.getByDisplayValue("Local")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Fast" })).toHaveAttribute("aria-pressed", "true");

    fireEvent.click(screen.getByRole("button", { name: "Fast" }));
    fireEvent.click(screen.getByRole("button", { name: "Draft" }));
    fireEvent.click(screen.getByLabelText("models.annotation.favorite"));

    await advanceTimers(600);
    expect(onSave).toHaveBeenCalledWith({
      alias: "Local",
      notes: "saved",
      label_ids: [draftLabelId],
      favorite: true,
    });

    rerender(
      withRouter(
        <ModelAnnotationPopover
          open
          onOpenChange={() => undefined}
          subject={{
            modelId: "model-1",
            modelName: "Model 1",
            currentPreference: { alias: "Server", notes: "server", label_ids: [draftLabelId], favorite: true },
            labelDefinitions,
          }}
          persistence={{ onSave }}
        >
          <span>trigger</span>
        </ModelAnnotationPopover>,
      ),
    );

    expect(screen.getByDisplayValue("server")).toBeInTheDocument();
    expect(screen.getByDisplayValue("Server")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Draft" })).toHaveAttribute("aria-pressed", "true");
  });
});

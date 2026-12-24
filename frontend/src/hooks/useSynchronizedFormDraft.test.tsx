import { act, renderHook } from "@testing-library/react";
import { useForm } from "react-hook-form";
import { describe, expect, it } from "vitest";
import { synchronizeFormDraft, useSynchronizedFormDraft } from "./useSynchronizedFormDraft";

interface DraftValues {
  a: number;
  b: number;
  c?: number;
  items?: string[];
  policy?: { mode: string; delay: number };
}

describe("synchronizeFormDraft", () => {
  it("updates clean fields and preserves edited fields against an independently specified snapshot", () => {
    const result = synchronizeFormDraft({ a: 1, b: 1 }, { a: 5, b: 1 }, { a: 2, b: 9 });

    expect(result).toEqual({ a: 5, b: 9 });
  });

  it("returns a field to clean when the saved value meets the draft, then tracks later changes", () => {
    const first = synchronizeFormDraft({ a: 1, b: 1 }, { a: 5, b: 1 }, { a: 5, b: 2 });
    const second = synchronizeFormDraft({ a: 5, b: 2 }, first, { a: 9, b: 2 });

    expect(first).toEqual({ a: 5, b: 2 });
    expect(second).toEqual({ a: 9, b: 2 });
  });

  it("treats arrays atomically and preserves configured field groups as one value", () => {
    const result = synchronizeFormDraft(
      { a: 1, b: 1, items: ["old"], policy: { mode: "keep", delay: 10 } },
      { a: 1, b: 1, items: ["draft"], policy: { mode: "keep", delay: 20 } },
      { a: 2, b: 2, items: ["server"], policy: { mode: "delete", delay: 30 } },
      [["policy"]],
    );

    expect(result).toEqual({ a: 2, b: 2, items: ["draft"], policy: { mode: "keep", delay: 20 } });
  });

  it("preserves sibling fields as a group when any member is edited", () => {
    const result = synchronizeFormDraft(
      { enabled: true, threshold: 100, resize: true },
      { enabled: true, threshold: 200, resize: true },
      { enabled: false, threshold: 300, resize: false },
      [],
      [["enabled", "threshold"]],
    );

    expect(result).toEqual({ enabled: true, threshold: 200, resize: false });
  });
});

describe("useSynchronizedFormDraft", () => {
  it("applies a server correction to unchanged submitted values and keeps edits made while saving", async () => {
    let resolveSave: ((value: DraftValues) => void) | undefined;
    const { result, rerender } = renderHook(
      ({ values }: { values: DraftValues }) => {
        const form = useForm<DraftValues>({ defaultValues: values });
        const draft = useSynchronizedFormDraft({ values, getValues: form.getValues, reset: form.reset });
        return { form, draft };
      },
      { initialProps: { values: { a: 1, b: 1, c: 1 } } },
    );

    act(() => {
      result.current.form.setValue("a", 5, { shouldDirty: true });
      result.current.form.setValue("c", 5, { shouldDirty: true });
    });
    expect(result.current.form.getValues()).toEqual({ a: 5, b: 1, c: 5 });
    let savePromise: Promise<DraftValues> | undefined;
    act(() => {
      savePromise = result.current.draft.save(
        () =>
          new Promise<DraftValues>((resolve) => {
            resolveSave = resolve;
          }),
        (response) => response,
      );
      result.current.form.setValue("b", 8, { shouldDirty: true });
      result.current.form.setValue("c", 1, { shouldDirty: true });
    });
    await act(async () => {
      resolveSave?.({ a: 6, b: 2, c: 5 });
      await savePromise;
    });

    expect(result.current.form.getValues()).toEqual({ a: 6, b: 8, c: 1 });
    expect(result.current.form.formState.isDirty).toBe(true);
    rerender({ values: { a: 6, b: 2, c: 5 } });
    expect(result.current.form.getValues()).toEqual({ a: 6, b: 8, c: 1 });
  });

  it("merges a refreshed snapshot after a failed save without clearing the draft", async () => {
    let rejectSave: ((error: Error) => void) | undefined;
    const { result, rerender } = renderHook(
      ({ values }: { values: DraftValues }) => {
        const form = useForm<DraftValues>({ defaultValues: values });
        const draft = useSynchronizedFormDraft({ values, getValues: form.getValues, reset: form.reset });
        return { form, draft };
      },
      { initialProps: { values: { a: 1, b: 1, c: 1 } } },
    );

    act(() => result.current.form.setValue("a", 5, { shouldDirty: true }));
    let savePromise: Promise<DraftValues> | undefined;
    act(() => {
      savePromise = result.current.draft.save(
        () =>
          new Promise<DraftValues>((_resolve, reject) => {
            rejectSave = reject;
          }),
        (response) => response,
      );
    });
    rerender({ values: { a: 1, b: 9, c: 9 } });
    act(() => result.current.form.setValue("b", 6, { shouldDirty: true }));
    await act(async () => {
      rejectSave?.(new Error("save failed"));
      await expect(savePromise).rejects.toThrow("save failed");
    });

    expect(result.current.form.getValues()).toEqual({ a: 5, b: 6, c: 9 });
    expect(result.current.form.formState.isDirty).toBe(true);
  });
});

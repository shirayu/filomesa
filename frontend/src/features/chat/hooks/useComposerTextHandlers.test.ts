import { act, renderHook } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { trustedClientAttachmentId } from "@/types/local-ids";
import { trustedByteSize } from "@/types/semantic-types.gen";
import { useComposerTextHandlers } from "./useComposerTextHandlers";

describe("useComposerTextHandlers", () => {
  describe("handlePasteText", () => {
    it("attaches and returns true when the pasted text is at or above the threshold", () => {
      const attachPastedText = vi.fn();
      const { result } = renderHook(() =>
        useComposerTextHandlers({
          attachDisabled: false,
          longTextPasteAutoAttachThresholdBytes: trustedByteSize(5),
          attachPastedText,
          restoreTextFile: vi.fn(),
          setInputValue: vi.fn(),
        }),
      );

      const attached = result.current.handlePasteText("hello world");

      expect(attached).toBe(true);
      expect(attachPastedText).toHaveBeenCalledWith("hello world");
    });

    it("does not attach and returns false when below the threshold", () => {
      const attachPastedText = vi.fn();
      const { result } = renderHook(() =>
        useComposerTextHandlers({
          attachDisabled: false,
          longTextPasteAutoAttachThresholdBytes: trustedByteSize(100),
          attachPastedText,
          restoreTextFile: vi.fn(),
          setInputValue: vi.fn(),
        }),
      );

      const attached = result.current.handlePasteText("hi");

      expect(attached).toBe(false);
      expect(attachPastedText).not.toHaveBeenCalled();
    });

    it("does not attach when disabled", () => {
      const attachPastedText = vi.fn();
      const { result } = renderHook(() =>
        useComposerTextHandlers({
          attachDisabled: true,
          longTextPasteAutoAttachThresholdBytes: trustedByteSize(5),
          attachPastedText,
          restoreTextFile: vi.fn(),
          setInputValue: vi.fn(),
        }),
      );

      expect(result.current.handlePasteText("hello world")).toBe(false);
      expect(attachPastedText).not.toHaveBeenCalled();
    });

    it("does not attach when the threshold is null", () => {
      const attachPastedText = vi.fn();
      const { result } = renderHook(() =>
        useComposerTextHandlers({
          attachDisabled: false,
          longTextPasteAutoAttachThresholdBytes: null,
          attachPastedText,
          restoreTextFile: vi.fn(),
          setInputValue: vi.fn(),
        }),
      );

      expect(result.current.handlePasteText("hello world")).toBe(false);
      expect(attachPastedText).not.toHaveBeenCalled();
    });

    it("does not attach empty text", () => {
      const attachPastedText = vi.fn();
      const { result } = renderHook(() =>
        useComposerTextHandlers({
          attachDisabled: false,
          longTextPasteAutoAttachThresholdBytes: trustedByteSize(0),
          attachPastedText,
          restoreTextFile: vi.fn(),
          setInputValue: vi.fn(),
        }),
      );

      expect(result.current.handlePasteText("")).toBe(false);
      expect(attachPastedText).not.toHaveBeenCalled();
    });
  });

  describe("handleRestoreTextFile", () => {
    it("appends the restored file's text to non-empty input with a newline separator", () => {
      const setInputValue = vi.fn((update: (current: string) => string) => update("existing"));
      const restoreTextFile = vi.fn(() => ({ text: "restored" }));
      const { result } = renderHook(() =>
        useComposerTextHandlers({
          attachDisabled: false,
          longTextPasteAutoAttachThresholdBytes: null,
          attachPastedText: vi.fn(),
          restoreTextFile,
          setInputValue,
        }),
      );

      act(() => {
        result.current.handleRestoreTextFile(trustedClientAttachmentId("client-1"));
      });

      expect(setInputValue).toHaveBeenCalledTimes(1);
      expect(setInputValue.mock.results[0]?.value).toBe("existing\nrestored");
    });

    it("sets the restored file's text directly when the input is empty", () => {
      const setInputValue = vi.fn((update: (current: string) => string) => update(""));
      const restoreTextFile = vi.fn(() => ({ text: "restored" }));
      const { result } = renderHook(() =>
        useComposerTextHandlers({
          attachDisabled: false,
          longTextPasteAutoAttachThresholdBytes: null,
          attachPastedText: vi.fn(),
          restoreTextFile,
          setInputValue,
        }),
      );

      act(() => {
        result.current.handleRestoreTextFile(trustedClientAttachmentId("client-1"));
      });

      expect(setInputValue.mock.results[0]?.value).toBe("restored");
    });

    it("does nothing when there is no file to restore", () => {
      const setInputValue = vi.fn();
      const restoreTextFile = vi.fn(() => null);
      const { result } = renderHook(() =>
        useComposerTextHandlers({
          attachDisabled: false,
          longTextPasteAutoAttachThresholdBytes: null,
          attachPastedText: vi.fn(),
          restoreTextFile,
          setInputValue,
        }),
      );

      act(() => {
        result.current.handleRestoreTextFile(trustedClientAttachmentId("client-1"));
      });

      expect(setInputValue).not.toHaveBeenCalled();
    });
  });
});

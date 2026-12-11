import { renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { useChatPageEffects } from "./useChatPageEffects";
import {
  createParams,
  type EffectParams,
  setupDomEffectTestEnv,
  teardownDomEffectTestEnv,
} from "./useChatPageEffects.testUtils";

describe("useChatPageEffects - focus", () => {
  beforeEach(() => {
    setupDomEffectTestEnv();
  });

  afterEach(() => {
    document.body.replaceChildren();
    teardownDomEffectTestEnv();
  });

  it("does not refocus the composer when a send completes", () => {
    const textarea = document.createElement("textarea");
    document.body.append(textarea);
    const focus = vi.spyOn(textarea, "focus");
    textarea.focus();
    focus.mockClear();
    const params = createParams({ isLoading: true, isTempMode: true });
    const { rerender } = renderHook((nextParams: EffectParams) => useChatPageEffects(nextParams), {
      initialProps: params,
    });

    rerender({ ...params, isLoading: false });
    vi.advanceTimersByTime(250);

    expect(document.activeElement).toBe(textarea);
    expect(focus).not.toHaveBeenCalled();
  });

  it("preserves a search field focus when generation completes", () => {
    const textarea = document.createElement("textarea");
    const search = document.createElement("input");
    document.body.append(textarea, search);
    const focus = vi.spyOn(textarea, "focus");
    textarea.focus();
    focus.mockClear();
    const params = createParams({ isLoading: true });
    const { rerender } = renderHook((nextParams: EffectParams) => useChatPageEffects(nextParams), {
      initialProps: params,
    });

    search.focus();
    rerender({ ...params, isLoading: false });
    vi.advanceTimersByTime(250);

    expect(document.activeElement).toBe(search);
    expect(focus).not.toHaveBeenCalled();
  });

  it("does not refocus after focus changes during the former completion delay", () => {
    const textarea = document.createElement("textarea");
    const search = document.createElement("input");
    document.body.append(textarea, search);
    const focus = vi.spyOn(textarea, "focus");
    textarea.focus();
    focus.mockClear();
    const params = createParams({ isLoading: true });
    const { rerender } = renderHook((nextParams: EffectParams) => useChatPageEffects(nextParams), {
      initialProps: params,
    });

    rerender({ ...params, isLoading: false });
    vi.advanceTimersByTime(100);
    search.focus();
    vi.advanceTimersByTime(150);

    expect(document.activeElement).toBe(search);
    expect(focus).not.toHaveBeenCalled();
  });
});

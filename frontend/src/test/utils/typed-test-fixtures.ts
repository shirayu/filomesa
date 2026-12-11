import type { ReactNode } from "react";
import type { Action } from "sonner";

const requireValue = <T>(value: T | null | undefined, label: string): T => {
  if (value === null || value === undefined) {
    throw new Error(`Expected ${label} to be present`);
  }
  return value;
};

export const requireHtmlElement = (value: Element | null | undefined): HTMLElement => {
  const element = requireValue(value, "HTML element");
  if (!(element instanceof HTMLElement)) {
    throw new Error("Expected an HTMLElement");
  }
  return element;
};

export const requireHtmlInputElement = (value: Element | null | undefined): HTMLInputElement => {
  const element = requireValue(value, "input element");
  if (!(element instanceof HTMLInputElement)) {
    throw new Error("Expected an HTMLInputElement");
  }
  return element;
};

export const requireHtmlButtonElement = (value: Element | null | undefined): HTMLButtonElement => {
  const element = requireValue(value, "button element");
  if (!(element instanceof HTMLButtonElement)) {
    throw new Error("Expected an HTMLButtonElement");
  }
  return element;
};

export const requireHtmlTableElement = (value: Element | null | undefined): HTMLTableElement => {
  const element = requireValue(value, "table element");
  if (!(element instanceof HTMLTableElement)) {
    throw new Error("Expected an HTMLTableElement");
  }
  return element;
};

export const requireRequest = (value: unknown): Request => {
  if (value instanceof Request) {
    return value;
  }
  throw new Error("Expected a Request");
};

export const createApiResponse = <T>(data: T) => ({
  data,
  request: new Request("http://test.invalid"),
  response: new Response(),
});

export const createMessageEvent = <T>(data: T): MessageEvent<T> => new MessageEvent("message", { data });

export const createMediaQueryListEvent = (matches: boolean, media = ""): MediaQueryListEvent => {
  class TestMediaQueryListEvent extends Event implements MediaQueryListEvent {
    readonly matches = matches;
    readonly media = media;
  }

  return new TestMediaQueryListEvent("change");
};

export const createPromiseRejectionEvent = (reason: unknown): PromiseRejectionEvent => {
  return new PromiseRejectionEvent("unhandledrejection", { promise: new Promise(() => undefined), reason });
};

export const requireEventListener = (listener: EventListenerOrEventListenerObject): ((event: Event) => void) => {
  if (typeof listener === "function") {
    return listener;
  }
  return (event) => listener.handleEvent(event);
};

export const requireLockCallback = (value: unknown): ((lock: { name: string } | null) => unknown) => {
  if (typeof value !== "function") {
    throw new Error("Expected a lock callback");
  }
  return (lock) => Reflect.apply(value, undefined, [lock]);
};

export const requireAbortSignalOptions = (value: unknown): { signal: AbortSignal } => {
  if (typeof value === "object" && value !== null && "signal" in value && value.signal instanceof AbortSignal) {
    return { signal: value.signal };
  }
  throw new Error("Expected abort signal options");
};

export const requireSonnerAction = (value: ReactNode | Action | null | undefined): Action => {
  if (
    typeof value === "object" &&
    value !== null &&
    "label" in value &&
    typeof value.label === "string" &&
    "onClick" in value &&
    typeof value.onClick === "function"
  ) {
    return {
      label: String(value.label),
      onClick: (event) => Reflect.apply(value.onClick, undefined, [event]),
    };
  }
  throw new Error("Expected a sonner action");
};

export const parseJsonObject = (value: string): Record<string, unknown> => {
  const parsed: unknown = JSON.parse(value);
  if (typeof parsed !== "object" || parsed === null || Array.isArray(parsed)) {
    throw new Error("Expected a JSON object");
  }
  return Object.fromEntries(Object.entries(parsed));
};

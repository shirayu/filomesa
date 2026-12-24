import "@testing-library/jest-dom/vitest";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import type { RenderHookOptions, RenderOptions } from "@testing-library/react";
import { createElement, type ReactNode, useState } from "react";
import { vi } from "vitest";
import "@/lib/i18n";
import type { JsonEditorSurfaceProps } from "@/components/ui/json-editor-surface";
import { USER_SETTING_DEFAULTS } from "@/types/api/contracts.gen";
import type { UserSettingResponse } from "@/types/api/types.gen";
import {
  applyChatModelViewPatch,
  type ChatModelViewPatch,
  fromApiChatModelView,
  toApiChatModelView,
} from "@/utils/modelMeta";

// Tests drive JSON fields as a synchronous textarea; json-editor.test.tsx covers the real CodeMirror surface.
vi.mock("@/components/ui/json-editor-surface", () => ({
  JsonEditorSurface: (props: JsonEditorSurfaceProps) =>
    createElement("textarea", {
      value: props.value,
      onChange: (event: { target: { value: string } }) => props.onChange(event.target.value),
      placeholder: props.placeholder,
      "aria-label": props.ariaLabel,
      "aria-invalid": props.isInvalid ?? false,
      "aria-describedby": props.describedBy,
    }),
}));

vi.mock("@testing-library/react", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@testing-library/react")>();
  const { ModalActivityProvider } = await import("@/components/ui/modal-activity");
  const { NotificationProvider } = await import("@/features/notifications/NotificationProvider");
  const { NotificationCenterProvider } = await import("@/features/notifications/NotificationCenterProvider");
  const { NotificationSettingsProvider } = await import("@/features/notifications/NotificationSettingsProvider");

  const withGlobalProviders = (RequestedWrapper?: NonNullable<RenderOptions["wrapper"]>) => {
    return ({ children }: { children: ReactNode }) =>
      createElement(
        QueryClientProvider,
        { client: new QueryClient({ defaultOptions: { queries: { retry: false } } }) },
        createElement(
          ModalActivityProvider,
          null,
          createElement(
            NotificationSettingsProvider,
            null,
            createElement(
              NotificationCenterProvider,
              null,
              createElement(
                NotificationProvider,
                null,
                RequestedWrapper ? createElement(RequestedWrapper, null, children) : children,
              ),
            ),
          ),
        ),
      );
  };

  const render = (ui: ReactNode, options: RenderOptions = {}) => {
    return actual.render(ui, {
      ...options,
      wrapper: withGlobalProviders(options.wrapper),
    });
  };

  const renderHook = <TResult, TProps>(hookFn: (props: TProps) => TResult, options: RenderHookOptions<TProps> = {}) => {
    return actual.renderHook(hookFn, {
      ...options,
      wrapper: withGlobalProviders(options.wrapper),
    });
  };

  return { ...actual, render, renderHook };
});

// React 19 requires this flag for test-utils act() support in non-Jest runners
vi.stubGlobal("IS_REACT_ACT_ENVIRONMENT", true);

if (typeof Element !== "undefined") {
  if (!Element.prototype.hasPointerCapture) {
    Element.prototype.hasPointerCapture = () => false;
  }
  if (!Element.prototype.setPointerCapture) {
    Element.prototype.setPointerCapture = () => undefined;
  }
  if (!Element.prototype.releasePointerCapture) {
    Element.prototype.releasePointerCapture = () => undefined;
  }
  if (!Element.prototype.scrollIntoView) {
    Element.prototype.scrollIntoView = () => undefined;
  }
}

// Anchor-click navigation isn't implemented in jsdom and silently logs
// "Not implemented: navigation to another Document" instead of failing.
// Downloads must go through @/lib/downloadFile, which tests mock; a real
// click here means that mock is missing, so fail loudly instead of leaking
// a jsdom warning.
if (typeof HTMLAnchorElement !== "undefined") {
  HTMLAnchorElement.prototype.click = () => {
    throw new Error(
      "HTMLAnchorElement.click() was called in a test. Route downloads through @/lib/downloadFile and mock that module in tests instead of clicking a real anchor.",
    );
  };
}

// vitest@5.0.1's jsdom-compat URL.createObjectURL/revokeObjectURL shim reads a
// jsdom-internal Blob slot (`_buffer`) that jsdom 30.1.0+ renamed to `_bytes`,
// throwing "Cannot read properties of undefined (reading '_buffer')" for any
// Blob/File. Replace both with a jsdom-internals-independent implementation:
// tests only need a stable, revocable handle, not a resolvable object URL.
if (typeof URL !== "undefined" && typeof Blob !== "undefined") {
  const objectUrls = new Map<string, Blob>();
  let counter = 0;

  URL.createObjectURL = vi.fn((blob: Blob) => {
    const url = `blob:mock-${++counter}`;
    objectUrls.set(url, blob);
    return url;
  });

  URL.revokeObjectURL = vi.fn((url: string) => {
    objectUrls.delete(url);
  });
}

// Mock ResizeObserver for tests
global.ResizeObserver = class ResizeObserver {
  observe() {
    // Mock implementation
  }
  unobserve() {
    // Mock implementation
  }
  disconnect() {
    // Mock implementation
  }
};

// Mock IntersectionObserver for tests
global.IntersectionObserver = class IntersectionObserver {
  readonly root = null;
  readonly rootMargin = "";
  readonly scrollMargin = "";
  readonly thresholds: readonly number[] = [];

  observe() {
    // Mock implementation
  }
  unobserve() {
    // Mock implementation
  }
  disconnect() {
    // Mock implementation
  }

  takeRecords(): IntersectionObserverEntry[] {
    return [];
  }
};

// Mock useUserSetting hook globally for all tests
vi.mock("@/hooks/useUserSetting", () => {
  const mockSettingContext = () => {
    const [setting, setSetting] = useState<UserSettingResponse>({
      ...USER_SETTING_DEFAULTS,
      temporary_attachment_retention_hours: 24,
    });
    const enqueueChatModelViewPatch = vi.fn((patch: ChatModelViewPatch) => {
      setSetting((current) => {
        const currentChat = current.settings?.chat ?? USER_SETTING_DEFAULTS.settings.chat;
        return {
          ...current,
          settings: {
            ...USER_SETTING_DEFAULTS.settings,
            ...current.settings,
            chat: {
              ...currentChat,
              chat_model_view: toApiChatModelView(
                applyChatModelViewPatch(fromApiChatModelView(currentChat.chat_model_view), patch),
              ),
            },
          },
        };
      });
    });
    return {
      setting,
      syncSetting: vi.fn(),
      reloadSetting: vi.fn().mockResolvedValue(undefined),
      enqueueChatModelViewPatch,
      isLoading: false,
    };
  };

  return {
    useUserSetting: mockSettingContext,
    useOptionalUserSetting: mockSettingContext,
    UserSettingProvider: ({ children }: { children: React.ReactNode }) => children,
  };
});

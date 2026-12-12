import { act, fireEvent, render, screen } from "@testing-library/react";
import type { ComponentProps, PropsWithChildren } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { CHAT_BOUNDARY_KEYS } from "@/features/chat/shared/chatBoundaryKey";
import { ChatTreeBuilder, testMessageId } from "@/features/chat/test-utils";
import { buildMessageId } from "@/test/utils/semantic-type-builders";
import type { ChatTree, Message } from "@/types/chat";
import type { MessageId } from "@/types/semantic-types.gen";

const mockUseMediaQuery = vi.hoisted(() => vi.fn(() => true));

vi.mock("@/hooks/useMediaQuery", () => ({
  useMediaQuery: mockUseMediaQuery,
}));

vi.mock("react-i18next", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-i18next")>()),
  useTranslation: () => ({
    t: (key: string) => key,
  }),
}));

vi.mock("../../components/StreamingProgressIndicator", () => ({
  StreamingProgressIndicator: () => <div data-testid="streaming-progress-indicator" />,
}));

vi.mock("../../components/messageItemUtils", () => ({
  extractReasoningText: () => "",
  extractDisplayText: (message: { parts: Array<{ type: string; text?: string }> }) =>
    message.parts
      .filter((part) => part.type === "text")
      .map((part) => part.text ?? "")
      .join(" "),
}));

const mockVListHandle = vi.hoisted(() => ({
  scrollOffset: 0,
  viewportSize: 0,
  findItemIndex: vi.fn((_offset: number) => 0),
  getItemOffset: vi.fn((_index: number) => 0),
  getItemSize: vi.fn((_index: number) => 100),
}));
const capturedOnScroll = vi.hoisted(() => {
  const holder: { current: ((offset: number) => void) | null } = { current: null };
  return holder;
});

vi.mock("virtua", () => ({
  VList: ({
    children,
    data,
    ref,
    onScroll,
    ...props
  }: PropsWithChildren<{
    className?: string;
    data?: unknown;
    "data-testid"?: string;
    ref?: { current: unknown };
    onScroll?: (offset: number) => void;
  }>) => {
    if (ref) ref.current = mockVListHandle;
    capturedOnScroll.current = onScroll ?? null;
    return (
      <div data-testid={props["data-testid"] ?? "vlist"} {...(props.className ? { className: props.className } : {})}>
        {(() => {
          const childArray = Array.isArray(children) ? children : [children];
          const renderChild = childArray.find(
            (child): child is (item: unknown, index: number) => React.ReactNode => typeof child === "function",
          );
          const otherChildren = childArray.filter((child) => typeof child !== "function");

          if (typeof renderChild === "function" && Array.isArray(data)) {
            return [...data.map((item, index) => renderChild(item, index)), ...otherChildren];
          }

          return children;
        })()}
      </div>
    );
  },
}));

import { MessageListViewport } from "./MessageListViewport";

const minimapTree = new ChatTreeBuilder()
  .addRoot({ id: "m1", role: "user", text: "First" })
  .addChild("m1", { id: "a1", role: "assistant", text: "Second" })
  .addChild("a1", { id: "m2", role: "user", text: "Third" })
  .addChild("m2", { id: "a2", role: "assistant", text: "Fourth" })
  .addChild("a2", { id: "m3", role: "user", text: "Fifth" })
  .build();
const minimapMessages: Message[] = [
  minimapTree.nodeMap.get(testMessageId("m1"))!.message,
  minimapTree.nodeMap.get(testMessageId("a1"))!.message,
  minimapTree.nodeMap.get(testMessageId("m2"))!.message,
  minimapTree.nodeMap.get(testMessageId("a2"))!.message,
  minimapTree.nodeMap.get(testMessageId("m3"))!.message,
];

describe("MessageListViewport", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mockUseMediaQuery.mockReturnValue(true);
    mockVListHandle.scrollOffset = 0;
    mockVListHandle.viewportSize = 0;
    mockVListHandle.findItemIndex.mockReturnValue(0);
    mockVListHandle.getItemOffset.mockReturnValue(0);
    mockVListHandle.getItemSize.mockReturnValue(100);
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  type ViewportFlatProps = {
    isLoading: boolean;
    streamingMessageId: string | null;
    modelLoading?: ComponentProps<typeof MessageListViewport>["streaming"]["modelLoading"];
    generationProgressMessage: ComponentProps<typeof MessageListViewport>["streaming"]["generationProgressMessage"];
    showGenerationTime: boolean;
    keepGenerationTimeAfterCompletion: boolean;
    isAutoScrollPaused: boolean;
    onPauseAutoScroll: () => void;
    onResumeAutoScroll: () => void;
    onUserScrollIntent: () => void;
    vListRef: { current: null };
    onScroll: (offset: number) => void;
    editingViewportRef: (node: HTMLElement | null) => void;
    isEditingActive: boolean;
    isEditingVisible: boolean;
    onScrollToEditor: () => void;
    totalCount: number;
    itemContent: () => React.ReactElement;
    remountKey: string;
    pendingLabel: string;
    streamingItemIndex: number;
    minimapMessages: Message[];
    minimapTree: ChatTree;
    minimapActiveMessageId: MessageId | null;
    onMinimapJumpToMessage: (messageId: MessageId) => void;
    onMinimapOpenReady: (open: (() => void) | null) => void;
    onScrollToEdge: (edge: "first" | "last") => void;
  };

  const baseProps: ViewportFlatProps = {
    isLoading: false,
    streamingMessageId: "msg-1",
    generationProgressMessage: null,
    showGenerationTime: false,
    keepGenerationTimeAfterCompletion: false,
    isAutoScrollPaused: false,
    onPauseAutoScroll: vi.fn(),
    onResumeAutoScroll: vi.fn(),
    onUserScrollIntent: vi.fn(),
    vListRef: { current: null },
    onScroll: vi.fn(),
    editingViewportRef: vi.fn(),
    isEditingActive: false,
    isEditingVisible: true,
    onScrollToEditor: vi.fn(),
    totalCount: 1,
    itemContent: () => <div>message</div>,
    remountKey: `${CHAT_BOUNDARY_KEYS.new}:base`,
    pendingLabel: "pending",
    streamingItemIndex: -1,
    minimapMessages: [],
    minimapTree: { roots: [], nodeMap: new Map() },
    minimapActiveMessageId: null,
    onMinimapJumpToMessage: vi.fn(),
    onMinimapOpenReady: vi.fn(),
    onScrollToEdge: vi.fn(),
  };

  const makeProps = (overrides: Partial<ViewportFlatProps> = {}): ComponentProps<typeof MessageListViewport> => {
    const props = { ...baseProps, ...overrides };
    return {
      items: {
        totalCount: props.totalCount,
        itemContent: props.itemContent,
        remountKey: props.remountKey,
      },
      streaming: {
        streamingMessageId: props.streamingMessageId,
        modelLoading: props.modelLoading,
        generationProgressMessage: props.generationProgressMessage,
        streamingItemIndex: props.streamingItemIndex,
        pendingLabel: props.pendingLabel,
      },
      controller: {
        isAutoScrollPaused: props.isAutoScrollPaused,
        onPauseAutoScroll: props.onPauseAutoScroll,
        onResumeAutoScroll: props.onResumeAutoScroll,
        onUserScrollIntent: props.onUserScrollIntent,
        vListRef: props.vListRef,
        onScroll: props.onScroll,
        editingViewportRef: props.editingViewportRef,
      },
      editing: {
        isActive: props.isEditingActive,
        isVisible: props.isEditingVisible,
        onScrollToEditor: props.onScrollToEditor,
      },
      display: {
        isLoading: props.isLoading,
        showGenerationTime: props.showGenerationTime,
        keepGenerationTimeAfterCompletion: props.keepGenerationTimeAfterCompletion,
      },
      minimap: {
        messages: props.minimapMessages,
        chatTree: props.minimapTree,
        activeMessageId: props.minimapActiveMessageId,
        onJumpToMessage: props.onMinimapJumpToMessage,
        onOpenReady: props.onMinimapOpenReady,
        onScrollToEdge: props.onScrollToEdge,
      },
    };
  };

  const renderViewport = (overrides: Partial<ViewportFlatProps> = {}) =>
    render(<MessageListViewport {...makeProps(overrides)} />);

  it("does not report touch or wheel on the mobile edge jump buttons as user-scroll evidence", () => {
    mockUseMediaQuery.mockReturnValue(false);
    renderViewport({ totalCount: 5, minimapMessages, minimapTree, minimapActiveMessageId: testMessageId("m3") });
    const button = screen.getByRole("button", { name: "chat.messageNavigation.jumpToTop" });

    fireEvent.touchStart(button);
    fireEvent.touchMove(button);
    fireEvent.wheel(button, { deltaY: 12 });
    fireEvent.click(button);

    expect(baseProps.onUserScrollIntent).not.toHaveBeenCalled();
    expect(baseProps.onScrollToEdge).toHaveBeenCalledExactlyOnceWith("first");
  });

  it("shows the mobile edge jump buttons when the list has messages", () => {
    mockUseMediaQuery.mockReturnValue(false);
    renderViewport({ totalCount: 1 });

    expect(screen.getByTestId("message-list-edge-jump-buttons")).toBeInTheDocument();
  });

  it("hides the mobile edge jump buttons when the list is empty", () => {
    mockUseMediaQuery.mockReturnValue(false);
    renderViewport({ totalCount: 0 });

    expect(screen.queryByTestId("message-list-edge-jump-buttons")).not.toBeInTheDocument();
  });

  it("keeps the same VList owner while auto-follow is active or paused", () => {
    const rendered = renderViewport({ isAutoScrollPaused: false });
    const activeOwner = screen.getByTestId("message-list-scroll-owner");

    rendered.rerender(<MessageListViewport {...makeProps({ isAutoScrollPaused: true })} />);

    expect(screen.getByTestId("message-list-scroll-owner")).toBe(activeOwner);
    expect(screen.queryByTestId("message-list-native-scroll")).not.toBeInTheDocument();
  });

  it("keeps pending indicator outside VList while auto-scroll is active", () => {
    renderViewport({ isAutoScrollPaused: false, isLoading: true, streamingMessageId: null });

    const vlist = screen.getByTestId("message-list-scroll-owner");
    const pending = screen.getByTestId("message-list-pending");

    expect(vlist).not.toContainElement(pending);
  });

  it("forwards every wheel input as user-scroll evidence", () => {
    renderViewport({ isAutoScrollPaused: false });

    const viewport = screen.getByTestId("message-list-scroll-owner").parentElement;
    if (!(viewport instanceof HTMLElement)) throw new Error("viewport element not found");
    fireEvent.wheel(viewport, { deltaY: -12 });
    fireEvent.wheel(viewport, { deltaY: 12 });

    expect(baseProps.onUserScrollIntent).toHaveBeenCalledTimes(2);
  });

  it("still forwards wheel input as user-scroll evidence when the minimap is shown alongside it", () => {
    renderViewport({
      isAutoScrollPaused: false,
      totalCount: 5,
      minimapMessages,
      minimapTree,
      minimapActiveMessageId: testMessageId("m3"),
    });
    expect(screen.getByTestId("message-list-minimap")).toBeInTheDocument();

    const viewport = screen.getByTestId("message-list-scroll-owner").parentElement;
    if (!(viewport instanceof HTMLElement)) throw new Error("viewport element not found");
    fireEvent.wheel(viewport, { deltaY: -12 });

    expect(baseProps.onUserScrollIntent).toHaveBeenCalledTimes(1);
  });

  it("measures the visible-range tracker on every VList scroll notification and forwards it to the minimap", () => {
    const onOpenReady = vi.fn();
    mockVListHandle.viewportSize = 250;
    mockVListHandle.findItemIndex.mockImplementation((offset: number) => Math.floor(offset / 100));
    mockVListHandle.getItemOffset.mockImplementation((index: number) => index * 100);

    renderViewport({
      totalCount: 5,
      minimapMessages,
      minimapTree,
      minimapActiveMessageId: testMessageId("m3"),
      onMinimapOpenReady: onOpenReady,
    });

    act(() => capturedOnScroll.current?.(0));
    act(() => onOpenReady.mock.calls[onOpenReady.mock.calls.length - 1]?.[0]?.());

    expect(screen.getByTestId("message-list-minimap-popover")).toBeInTheDocument();
    expect(screen.getAllByTestId("message-list-minimap-visible-range-indicator").length).toBeGreaterThan(0);
  });

  it("still measures the tracker when the scroll notification would be a no-op for the follow controller", () => {
    // A zero-viewportSize/unmeasured notification is exactly the shape
    // useMessageScroll's own handleScroll early-returns on; the tracker must
    // still receive every onScroll call through the same composed callback.
    mockVListHandle.viewportSize = 0;

    renderViewport({ isAutoScrollPaused: false });

    capturedOnScroll.current?.(0);

    expect(baseProps.onScroll).toHaveBeenCalledWith(0);
  });

  it("keeps the minimap and the generation overlay both present without either replacing the other", () => {
    const assistantMessage = {
      id: buildMessageId("msg-1"),
      role: "assistant" as const,
      parts: [],
      text_content: "Hello",
      session_id: null,
      user_id: null,
      parent_chat_message_id: null,
      created_at: "2024-01-01T00:00:00Z",
      isStreaming: true,
    };
    renderViewport({
      totalCount: 5,
      minimapMessages,
      minimapTree,
      minimapActiveMessageId: testMessageId("m3"),
      showGenerationTime: true,
      generationProgressMessage: assistantMessage,
      streamingMessageId: buildMessageId("msg-1"),
    });

    expect(screen.getByTestId("message-list-minimap")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "chat.generation.pauseAutoScroll" })).toBeInTheDocument();
  });

  it("keeps the pending indicator outside the VList owner", () => {
    renderViewport({ isLoading: true, streamingMessageId: null });
    expect(screen.getByTestId("message-list-scroll-owner")).not.toContainElement(
      screen.getByTestId("message-list-pending"),
    );
  });

  it("does not show pending indicator when streamingMessageId is set", () => {
    renderViewport({ isAutoScrollPaused: false, isLoading: true, streamingMessageId: "msg-1" });
    expect(screen.queryByTestId("message-list-pending")).not.toBeInTheDocument();
  });

  it("shows the provider model-loading event outside the virtualised list", () => {
    renderViewport({
      modelLoading: { type: "model_loading", queue_position: 2 },
    });

    const indicator = screen.getByTestId("model-loading-status");
    expect(indicator).toHaveTextContent("chat.generation.modelLoading");
    expect(indicator).toHaveTextContent("chat.generation.queuePosition: 2");
    expect(screen.getByTestId("message-list-scroll-owner")).not.toContainElement(indicator);
  });

  it("re-arms user-scroll evidence throughout a touch gesture", () => {
    renderViewport({ isAutoScrollPaused: false });
    const viewport = screen.getByTestId("message-list-scroll-owner").parentElement;
    if (!(viewport instanceof HTMLElement)) throw new Error("viewport element not found");

    fireEvent.touchStart(viewport, { touches: [{ clientY: 100 }] });
    fireEvent.touchMove(viewport, { touches: [{ clientY: 115 }] });
    fireEvent.touchMove(viewport, { touches: [{ clientY: 130 }] });

    expect(baseProps.onUserScrollIntent).toHaveBeenCalledTimes(3);
  });

  it("shows generation overlay with pause/resume button when showGenerationTime=true and role is assistant", () => {
    const assistantMessage = {
      id: buildMessageId("msg-1"),
      role: "assistant" as const,
      parts: [],
      text_content: "Hello",
      session_id: null,
      user_id: null,
      parent_chat_message_id: null,
      created_at: "2024-01-01T00:00:00Z",
      isStreaming: true,
    };
    renderViewport({
      isAutoScrollPaused: false,
      showGenerationTime: true,
      generationProgressMessage: assistantMessage,
      streamingMessageId: buildMessageId("msg-1"),
    });
    expect(screen.getByRole("button", { name: "chat.generation.pauseAutoScroll" })).toBeInTheDocument();
  });

  it("shows the editing offscreen indicator only when active and invisible, and its click callback fires once", () => {
    const onScrollToEditor = vi.fn();
    renderViewport({ isEditingActive: true, isEditingVisible: false, onScrollToEditor });

    const button = screen.getByRole("button", { name: "chat.edit.offscreenIndicator" });
    fireEvent.click(button);
    expect(onScrollToEditor).toHaveBeenCalledTimes(1);
  });

  it("does not show the editing offscreen indicator when inactive", () => {
    renderViewport({ isEditingActive: false, isEditingVisible: false });
    expect(screen.queryByRole("button", { name: "chat.edit.offscreenIndicator" })).not.toBeInTheDocument();
  });

  it("does not show the editing offscreen indicator when active and visible", () => {
    renderViewport({ isEditingActive: true, isEditingVisible: true });
    expect(screen.queryByRole("button", { name: "chat.edit.offscreenIndicator" })).not.toBeInTheDocument();
  });

  it("keeps the generation overlay and editing indicator both operable in the same overlay owner", () => {
    const assistantMessage = {
      id: buildMessageId("msg-1"),
      role: "assistant" as const,
      parts: [],
      text_content: "Hello",
      session_id: null,
      user_id: null,
      parent_chat_message_id: null,
      created_at: "2024-01-01T00:00:00Z",
      isStreaming: true,
    };
    const onScrollToEditor = vi.fn();
    renderViewport({
      showGenerationTime: true,
      generationProgressMessage: assistantMessage,
      streamingMessageId: buildMessageId("msg-1"),
      isEditingActive: true,
      isEditingVisible: false,
      onScrollToEditor,
    });

    const overlay = screen.getByTestId("message-list-overlay");
    const pauseButton = screen.getByRole("button", { name: "chat.generation.pauseAutoScroll" });
    const editorButton = screen.getByRole("button", { name: "chat.edit.offscreenIndicator" });
    expect(overlay).toContainElement(pauseButton);
    expect(overlay).toContainElement(editorButton);

    fireEvent.click(editorButton);
    expect(onScrollToEditor).toHaveBeenCalledTimes(1);
  });

  it("shows resume button label when auto-scroll is paused in overlay", () => {
    const assistantMessage = {
      id: buildMessageId("msg-1"),
      role: "assistant" as const,
      parts: [],
      text_content: "Hello",
      session_id: null,
      user_id: null,
      parent_chat_message_id: null,
      created_at: "2024-01-01T00:00:00Z",
      isStreaming: true,
    };
    renderViewport({
      isAutoScrollPaused: true,
      showGenerationTime: true,
      generationProgressMessage: assistantMessage,
      streamingMessageId: buildMessageId("msg-1"),
    });
    expect(screen.getByRole("button", { name: "chat.generation.resumeAutoScroll" })).toBeInTheDocument();
  });
});

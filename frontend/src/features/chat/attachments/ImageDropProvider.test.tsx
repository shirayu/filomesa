import { act, fireEvent, render as renderWithoutProviders, screen } from "@testing-library/react";
import { type ReactElement, useMemo } from "react";
import { describe, expect, it, vi } from "vitest";
import { ModalActivityProvider, useRegisterModalActivity } from "@/components/ui/modal-activity";
import type { DropDataTransfer } from "./dropDataTransfer";
import {
  classifyDropItems,
  ImageDropProvider,
  type ImageDropTargetKind,
  useImageDropTarget,
} from "./ImageDropProvider";

const mockNotify = vi.fn();

vi.mock("@/hooks/useNotifications", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/hooks/useNotifications")>();
  return { ...actual, useNotificationActions: () => ({ notify: mockNotify }) };
});

const render = (ui: ReactElement) =>
  renderWithoutProviders(ui, {
    wrapper: ({ children }) => <ModalActivityProvider>{children}</ModalActivityProvider>,
  });

const ActiveModal = () => {
  useRegisterModalActivity();
  return <div role="dialog" aria-modal="true" />;
};

const DropScenario = ({ modal = false, onItems }: { modal?: boolean; onItems: () => void }) => (
  <ImageDropProvider>
    <Target kind="composer" onItems={onItems} />
    {modal && <ActiveModal />}
  </ImageDropProvider>
);

const Target = ({
  kind,
  enabled = true,
  onItems,
  onChatZipFile,
}: {
  kind: ImageDropTargetKind;
  enabled?: boolean;
  onItems: () => void;
  onChatZipFile?: (file: File) => void;
}) => {
  const target = useMemo(
    () => ({
      kind,
      priority: kind === "message-edit" ? 100 : 0,
      availability: enabled ? ({ enabled: true } as const) : ({ enabled: false, reason: "max_count" } as const),
      onItems,
      onChatZipFile,
    }),
    [enabled, kind, onChatZipFile, onItems],
  );
  const display = useImageDropTarget(target);
  if (!display.isTargeted) return null;
  return (
    <div data-testid={`drop-target-${kind}`} data-image-drop-target-active={display.isTargeted ? "true" : undefined}>
      {display.isAvailable
        ? kind === "message-edit"
          ? "Drop images here to attach to the message being edited"
          : "Drop images here to attach"
        : `Unavailable: ${display.unavailableReason}`}
    </div>
  );
};

const dropFile = () => {
  const file = new File(["image"], "image.png", { type: "image/png" });
  fireEvent.drop(window, { dataTransfer: { files: [file], types: ["Files"] } });
};

describe("ImageDropProvider", () => {
  it("classifies files, directories, and non-file transfer items", () => {
    const file = new File(["image"], "image.png", { type: "image/png" });
    const dataTransfer: DropDataTransfer = {
      files: [file],
      items: [
        { kind: "string" },
        {
          kind: "file",
          webkitGetAsEntry: () => ({ isDirectory: true, name: "photos" }),
          getAsFile: () => null,
        },
        {
          kind: "file",
          webkitGetAsEntry: () => null,
          getAsFile: () => file,
        },
        {
          kind: "file",
          webkitGetAsEntry: () => null,
          getAsFile: () => null,
        },
      ],
    };

    expect(classifyDropItems(dataTransfer)).toEqual([
      { kind: "directory", name: "photos" },
      { kind: "file", file },
    ]);
  });

  it("delivers one drop exactly once to the highest-priority target", () => {
    const composer = vi.fn();
    const editor = vi.fn();
    render(
      <ImageDropProvider>
        <Target kind="composer" onItems={composer} />
        <Target kind="message-edit" onItems={editor} />
      </ImageDropProvider>,
    );

    dropFile();

    expect(editor).toHaveBeenCalledOnce();
    expect(composer).not.toHaveBeenCalled();
  });

  it.each([
    ["session.zip", ""],
    ["SESSION.ZIP", ""],
    ["session.bin", "application/zip"],
  ])("routes ZIP chat imports for %s without attaching", (name, type) => {
    const onItems = vi.fn();
    const onChatZipFile = vi.fn();
    render(
      <ImageDropProvider>
        <Target kind="composer" onItems={onItems} onChatZipFile={onChatZipFile} />
      </ImageDropProvider>,
    );
    const file = new File(["zip"], name, { type });

    fireEvent.drop(window, { dataTransfer: { files: [file], types: ["Files"] } });

    expect(onChatZipFile).toHaveBeenCalledOnce();
    expect(onChatZipFile).toHaveBeenCalledWith(file);
    expect(onItems).not.toHaveBeenCalled();
  });

  it("does not fall through to the composer when the editor is disabled", () => {
    const composer = vi.fn();
    render(
      <ImageDropProvider>
        <Target kind="composer" onItems={composer} />
        <Target kind="message-edit" enabled={false} onItems={vi.fn()} />
      </ImageDropProvider>,
    );

    const event = new Event("drop", { bubbles: true, cancelable: true });
    Object.defineProperty(event, "dataTransfer", {
      value: { files: [new File(["image"], "image.png", { type: "image/png" })], types: ["Files"] },
    });
    window.dispatchEvent(event);

    expect(event.defaultPrevented).toBe(true);
    expect(composer).not.toHaveBeenCalled();
    expect(mockNotify).toHaveBeenCalledWith({
      kind: "user-message",
      level: "info",
      source: "chat",
      message: "The maximum image count has been reached.",
    });
  });

  it.each([
    ["composer", false],
    ["message-edit", true],
  ] as const)("does not deliver a drop to the %s while a modal is open", (kind, includeComposer) => {
    const onItems = vi.fn();
    render(
      <ImageDropProvider>
        {includeComposer && <Target kind="composer" onItems={vi.fn()} />}
        <Target kind={kind} onItems={onItems} />
        <ActiveModal />
      </ImageDropProvider>,
    );
    const event = new Event("drop", { bubbles: true, cancelable: true });
    Object.defineProperty(event, "dataTransfer", {
      value: { files: [new File(["image"], "image.png", { type: "image/png" })], types: ["Files"] },
    });

    window.dispatchEvent(event);

    expect(event.defaultPrevented).toBe(true);
    expect(onItems).not.toHaveBeenCalled();
  });

  it("restores the composer after the editor unregisters", () => {
    const composer = vi.fn();
    const editor = vi.fn();
    const { rerender } = render(
      <ImageDropProvider>
        <Target kind="composer" onItems={composer} />
        <Target kind="message-edit" onItems={editor} />
      </ImageDropProvider>,
    );
    rerender(
      <ImageDropProvider>
        <Target kind="composer" onItems={composer} />
      </ImageDropProvider>,
    );

    dropFile();

    expect(composer).toHaveBeenCalledOnce();
    expect(editor).not.toHaveBeenCalled();
  });

  it("keeps the overlay until nested dragleave events balance", () => {
    render(
      <ImageDropProvider>
        <Target kind="composer" onItems={vi.fn()} />
      </ImageDropProvider>,
    );

    act(() => {
      fireEvent.dragEnter(window, { dataTransfer: { types: ["Files"] } });
      fireEvent.dragEnter(window, { dataTransfer: { types: ["Files"] } });
      fireEvent.dragLeave(window, { dataTransfer: { types: ["Files"] } });
    });
    expect(screen.getByText("Drop images here to attach")).toBeInTheDocument();
    expect(screen.getByTestId("image-drop-dimming-overlay")).toBeInTheDocument();

    fireEvent.dragLeave(window, { dataTransfer: { types: ["Files"] }, relatedTarget: null });
    expect(screen.queryByText("Drop images here to attach")).not.toBeInTheDocument();
    expect(screen.queryByTestId("image-drop-dimming-overlay")).not.toBeInTheDocument();
  });

  it("dims around the selected target without covering its bounds", () => {
    const getBoundingClientRect = vi
      .spyOn(HTMLElement.prototype, "getBoundingClientRect")
      .mockReturnValue(DOMRect.fromRect({ x: 100, y: 100, width: 200, height: 100 }));
    render(
      <ImageDropProvider>
        <Target kind="composer" onItems={vi.fn()} />
      </ImageDropProvider>,
    );

    fireEvent.dragEnter(window, { dataTransfer: { types: ["Files"] } });

    const panels = screen.getByTestId("image-drop-dimming-overlay").children;
    expect(panels).toHaveLength(4);
    expect(panels[0]).toHaveStyle({ height: "100px" });
    expect(panels[1]).toHaveStyle({ top: "200px" });
    expect(panels[2]).toHaveStyle({ width: "100px", top: "100px", height: "100px" });
    expect(panels[3]).toHaveStyle({ left: "300px", top: "100px", height: "100px" });
    getBoundingClientRect.mockRestore();
  });

  it("prevents browser file handling during dragover", () => {
    render(
      <ImageDropProvider>
        <Target kind="composer" onItems={vi.fn()} />
      </ImageDropProvider>,
    );
    const dataTransfer = { types: ["Files"], dropEffect: "none" };
    const event = new Event("dragover", { bubbles: true, cancelable: true });
    Object.defineProperty(event, "dataTransfer", { value: dataTransfer });

    window.dispatchEvent(event);

    expect(event.defaultPrevented).toBe(true);
    expect(dataTransfer.dropEffect).toBe("copy");
  });

  it("keeps the disabled editor targeted and sets dropEffect to none", () => {
    render(
      <ImageDropProvider>
        <Target kind="composer" onItems={vi.fn()} />
        <Target kind="message-edit" enabled={false} onItems={vi.fn()} />
      </ImageDropProvider>,
    );
    fireEvent.dragEnter(window, { dataTransfer: { types: ["Files"] } });
    expect(screen.getByTestId("drop-target-message-edit")).toHaveTextContent("Unavailable: max_count");
    expect(screen.queryByTestId("drop-target-composer")).not.toBeInTheDocument();

    const dataTransfer = { types: ["Files"], dropEffect: "copy" };
    fireEvent.dragOver(window, { dataTransfer });
    expect(dataTransfer.dropEffect).toBe("none");
  });

  it("updates the targeted availability during an active drag", () => {
    const onItems = vi.fn();
    const { rerender } = render(
      <ImageDropProvider>
        <Target kind="composer" onItems={onItems} />
      </ImageDropProvider>,
    );
    fireEvent.dragEnter(window, { dataTransfer: { types: ["Files"] } });
    expect(screen.getByTestId("drop-target-composer")).toHaveTextContent("Drop images here to attach");

    rerender(
      <ImageDropProvider>
        <Target kind="composer" enabled={false} onItems={onItems} />
      </ImageDropProvider>,
    );
    expect(screen.getByTestId("drop-target-composer")).toHaveTextContent("Unavailable: max_count");
  });

  it("suppresses the rest of a drag session when a modal opens mid-drag", () => {
    const onItems = vi.fn();
    const { rerender } = render(<DropScenario onItems={onItems} />);
    fireEvent.dragEnter(window, { dataTransfer: { types: ["Files"] } });
    expect(screen.getByText("Drop images here to attach")).toBeInTheDocument();

    rerender(<DropScenario modal onItems={onItems} />);
    expect(screen.queryByText("Drop images here to attach")).not.toBeInTheDocument();
    rerender(<DropScenario onItems={onItems} />);
    dropFile();

    expect(onItems).not.toHaveBeenCalled();
  });

  it("clears a suppressed session on dragend so a new drag can be delivered", () => {
    const onItems = vi.fn();
    const { rerender } = render(<DropScenario modal onItems={onItems} />);
    fireEvent.dragEnter(window, { dataTransfer: { types: ["Files"] } });
    rerender(<DropScenario onItems={onItems} />);
    fireEvent(window, new Event("dragend", { bubbles: true }));

    fireEvent.dragEnter(window, { dataTransfer: { types: ["Files"] } });
    dropFile();

    expect(onItems).toHaveBeenCalledOnce();
  });
});

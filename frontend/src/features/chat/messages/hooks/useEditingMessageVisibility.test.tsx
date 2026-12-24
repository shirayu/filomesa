import { render } from "@testing-library/react";
import { createRef } from "react";
import type { VListHandle } from "virtua";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { type MessageId, parseMessageId } from "@/types/semantic-types.gen";
import { useEditingMessageVisibility } from "./useEditingMessageVisibility";

const first = parseMessageId("11111111-1111-4111-8111-111111111111");
const second = parseMessageId("22222222-2222-4222-8222-222222222222");
const vListRef = createRef<VListHandle>();

type HarnessProps = {
  editingMessageId: MessageId | null;
  isTargetMounted?: boolean;
  onVisibility: (visible: boolean) => void;
};

const Harness = ({ editingMessageId, isTargetMounted = true, onVisibility }: HarnessProps) => {
  const { editingTargetRef, editingViewportRef, isEditingMessageVisible } = useEditingMessageVisibility({
    messages: [],
    editingMessageId,
    vListRef,
  });
  onVisibility(isEditingMessageVisible);
  return (
    <div ref={editingViewportRef}>
      {editingMessageId !== null && isTargetMounted && <div key={editingMessageId} ref={editingTargetRef} />}
    </div>
  );
};

describe("useEditingMessageVisibility", () => {
  // The observer never reports, so the asserted value comes from the hook's own transitions.
  beforeEach(() => {
    vi.stubGlobal(
      "IntersectionObserver",
      class {
        observe = vi.fn();
        disconnect = vi.fn();
      },
    );
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("reports the editor as hidden when its target detaches while editing", () => {
    const onVisibility = vi.fn();
    const view = render(<Harness editingMessageId={first} onVisibility={onVisibility} />);

    view.rerender(<Harness editingMessageId={first} isTargetMounted={false} onVisibility={onVisibility} />);

    expect(onVisibility).toHaveBeenLastCalledWith(false);
  });

  it.each([
    ["another message", second],
    ["no message", null],
  ])("does not carry the previous target's detach over to %s", (_name, next) => {
    const onVisibility = vi.fn();
    const view = render(<Harness editingMessageId={first} onVisibility={onVisibility} />);

    view.rerender(<Harness editingMessageId={next} onVisibility={onVisibility} />);

    expect(onVisibility).toHaveBeenLastCalledWith(true);
  });
});

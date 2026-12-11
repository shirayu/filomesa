import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen } from "@/test/utils/test-utils";
import { AutoExpandingTextarea } from "./AutoExpandingTextarea";

describe("AutoExpandingTextarea", () => {
  beforeEach(() => {
    vi.spyOn(window, "requestAnimationFrame").mockImplementation((callback: FrameRequestCallback) => {
      callback(0);
      return 1;
    });
    vi.spyOn(window, "cancelAnimationFrame").mockImplementation(() => {});
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("keeps explicit height after focus when measured height is unchanged", () => {
    vi.spyOn(HTMLTextAreaElement.prototype, "scrollHeight", "get").mockReturnValue(120);

    render(
      <AutoExpandingTextarea
        value={"line1\nline2\nline3\nline4"}
        onChange={() => {}}
        maxRows={Number.POSITIVE_INFINITY}
      />,
    );

    const textarea = screen.getByRole<HTMLTextAreaElement>("textbox");

    fireEvent.focus(textarea);

    expect(textarea.style.height).toBe("120px");
  });

  it("recalculates height when controlled value is updated externally", () => {
    let mockedScrollHeight = 72;
    vi.spyOn(HTMLTextAreaElement.prototype, "scrollHeight", "get").mockImplementation(() => mockedScrollHeight);

    const { rerender } = render(
      <AutoExpandingTextarea value={"line1"} onChange={() => {}} maxRows={Number.POSITIVE_INFINITY} />,
    );

    const textarea = screen.getByRole<HTMLTextAreaElement>("textbox");
    expect(textarea.style.height).toBe("72px");

    mockedScrollHeight = 168;
    rerender(
      <AutoExpandingTextarea
        value={"line1\nline2\nline3\nline4\nline5\nline6\nline7"}
        onChange={() => {}}
        maxRows={Number.POSITIVE_INFINITY}
      />,
    );

    expect(textarea.style.height).toBe("168px");
  });

  it("switches overflowY based on maxRows limit", () => {
    let mockedScrollHeight = 200;
    vi.spyOn(HTMLTextAreaElement.prototype, "scrollHeight", "get").mockImplementation(() => mockedScrollHeight);

    const { rerender } = render(
      <AutoExpandingTextarea value={"long content"} onChange={() => {}} minRows={1} maxRows={3} lineHeight={24} />,
    );

    const textarea = screen.getByRole<HTMLTextAreaElement>("textbox");
    expect(textarea.style.height).toBe("72px");
    expect(textarea.style.overflowY).toBe("auto");

    mockedScrollHeight = 40;
    rerender(
      <AutoExpandingTextarea value={"short\ncontent"} onChange={() => {}} minRows={1} maxRows={3} lineHeight={24} />,
    );

    expect(textarea.style.height).toBe("40px");
    expect(textarea.style.overflowY).toBe("hidden");
  });

  it("keeps explicit height across repeated focus events", () => {
    vi.spyOn(HTMLTextAreaElement.prototype, "scrollHeight", "get").mockReturnValue(120);

    render(
      <AutoExpandingTextarea
        value={"line1\nline2\nline3\nline4"}
        onChange={() => {}}
        maxRows={Number.POSITIVE_INFINITY}
      />,
    );

    const textarea = screen.getByRole<HTMLTextAreaElement>("textbox");

    fireEvent.focus(textarea);
    expect(textarea.style.height).toBe("120px");

    fireEvent.blur(textarea);
    fireEvent.focus(textarea);
    expect(textarea.style.height).toBe("120px");
  });

  it("does not render a resize handle by default", () => {
    render(<AutoExpandingTextarea value="text" onChange={() => {}} />);

    expect(screen.queryByRole("button", { name: "Resize input" })).not.toBeInTheDocument();
  });

  it("resizes vertically from the top handle", () => {
    vi.spyOn(HTMLTextAreaElement.prototype, "scrollHeight", "get").mockReturnValue(120);

    render(<AutoExpandingTextarea value="text" onChange={() => {}} resizeHandles={["top"]} />);

    const textarea = screen.getByRole<HTMLTextAreaElement>("textbox");
    const handle = screen.getByRole("button", { name: "Resize input" });

    fireEvent.pointerDown(handle, { clientY: 100, pointerId: 1 });
    fireEvent.pointerMove(window, { clientY: 52, pointerId: 1 });
    fireEvent.pointerUp(window, { pointerId: 1 });

    expect(textarea.style.height).toBe("168px");
  });

  it("resizes vertically from the bottom handle in the opposite direction", () => {
    vi.spyOn(HTMLTextAreaElement.prototype, "scrollHeight", "get").mockReturnValue(120);

    render(<AutoExpandingTextarea value="text" onChange={() => {}} resizeHandles={["bottom"]} />);

    const textarea = screen.getByRole<HTMLTextAreaElement>("textbox");
    const handle = screen.getByRole("button", { name: "Resize input" });

    fireEvent.pointerDown(handle, { clientY: 100, pointerId: 1 });
    fireEvent.pointerMove(window, { clientY: 148, pointerId: 1 });
    fireEvent.pointerUp(window, { pointerId: 1 });

    expect(textarea.style.height).toBe("168px");
  });

  it("renders independent top and bottom handles when both are enabled", () => {
    vi.spyOn(HTMLTextAreaElement.prototype, "scrollHeight", "get").mockReturnValue(120);

    render(<AutoExpandingTextarea value="text" onChange={() => {}} resizeHandles={["top", "bottom"]} />);

    expect(screen.getAllByRole("button", { name: "Resize input" })).toHaveLength(2);
  });

  it("keeps the manually selected height when the value gains a line", () => {
    vi.spyOn(HTMLTextAreaElement.prototype, "scrollHeight", "get").mockReturnValue(120);

    const { rerender } = render(<AutoExpandingTextarea value="text" onChange={() => {}} resizeHandles={["top"]} />);
    const textarea = screen.getByRole<HTMLTextAreaElement>("textbox");
    const handle = screen.getByRole("button", { name: "Resize input" });

    fireEvent.pointerDown(handle, { clientY: 100, pointerId: 1 });
    fireEvent.pointerMove(window, { clientY: 52, pointerId: 1 });
    fireEvent.pointerUp(window, { pointerId: 1 });
    expect(textarea.style.height).toBe("168px");

    rerender(<AutoExpandingTextarea value="text\nwith another line" onChange={() => {}} resizeHandles={["top"]} />);

    expect(textarea.style.height).toBe("168px");
  });

  it("generates id and name when neither is provided", () => {
    render(<AutoExpandingTextarea value="" onChange={() => {}} />);

    const textarea = screen.getByRole("textbox");

    expect(textarea).toHaveAttribute("id");
    expect(textarea).toHaveAttribute("name", textarea.getAttribute("id"));
  });

  it("preserves explicit id and name", () => {
    render(<AutoExpandingTextarea id="chat-input" name="message" value="" onChange={() => {}} />);

    const textarea = screen.getByRole("textbox");

    expect(textarea).toHaveAttribute("id", "chat-input");
    expect(textarea).toHaveAttribute("name", "message");
  });
});

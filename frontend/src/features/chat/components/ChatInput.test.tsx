import { fireEvent, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { render } from "@/test/utils/test-utils";
import { ChatInput } from "./ChatInput";

const mockUseMediaQuery = vi.hoisted(() => vi.fn(() => true));

vi.mock("@/hooks/useMediaQuery", () => ({
  useMediaQuery: mockUseMediaQuery,
}));

describe("ChatInput", () => {
  const mockOnInputChange = vi.fn();
  const mockOnSendMessage = vi.fn();

  const defaultProps = {
    inputValue: "",
    onInputChange: mockOnInputChange,
    onSendMessage: mockOnSendMessage,
    isLoading: false,
  };

  beforeEach(() => {
    vi.clearAllMocks();
    mockUseMediaQuery.mockReturnValue(true);
  });

  it("shows a visual placeholder while keeping the accessible name", () => {
    render(<ChatInput {...defaultProps} />);

    const textarea = screen.getByRole("textbox", { name: "Chat message" });
    expect(textarea).toHaveAttribute("placeholder", "Type a message...");
  });

  describe("Enter key message sending", () => {
    it("sends message when Enter key is pressed", async () => {
      const user = userEvent.setup();

      render(<ChatInput {...defaultProps} inputValue="test message" />);

      const textarea = screen.getByRole("textbox");
      await user.click(textarea);
      await user.keyboard("{Enter}");

      expect(mockOnSendMessage).toHaveBeenCalledTimes(1);
    });

    it("does not send message with whitespace-only input", async () => {
      const user = userEvent.setup();

      render(<ChatInput {...defaultProps} inputValue="   " />);

      const textarea = screen.getByRole("textbox");
      await user.click(textarea);
      await user.keyboard("{Enter}");

      expect(mockOnSendMessage).not.toHaveBeenCalled();
    });

    it("does not send message with empty input", async () => {
      const user = userEvent.setup();

      render(<ChatInput {...defaultProps} inputValue="" />);

      const textarea = screen.getByRole("textbox");
      await user.click(textarea);
      await user.keyboard("{Enter}");

      expect(mockOnSendMessage).not.toHaveBeenCalled();
    });
  });

  describe("Shift+Enter line break functionality", () => {
    it("allows line break with Shift+Enter (preventDefault not called)", async () => {
      const preventDefault = vi.fn();

      render(<ChatInput {...defaultProps} inputValue="test" />);

      const textarea = screen.getByRole("textbox");

      // Directly fire Shift+Enter event
      fireEvent.keyDown(textarea, {
        key: "Enter",
        shiftKey: true,
        preventDefault,
      });

      expect(preventDefault).not.toHaveBeenCalled();
      expect(mockOnSendMessage).not.toHaveBeenCalled();
    });

    it("prevents default behavior on normal Enter", async () => {
      const user = userEvent.setup();

      render(<ChatInput {...defaultProps} inputValue="test" />);

      const textarea = screen.getByRole("textbox");
      await user.click(textarea);
      await user.keyboard("{Enter}");

      expect(mockOnSendMessage).toHaveBeenCalled();
    });
  });

  describe("compact keyboard contract", () => {
    it("keeps Enter as a newline on compact viewports", () => {
      mockUseMediaQuery.mockReturnValue(false);
      const preventDefault = vi.fn();

      render(<ChatInput {...defaultProps} inputValue="test" />);

      fireEvent.keyDown(screen.getByRole("textbox"), {
        key: "Enter",
        preventDefault,
      });

      expect(screen.getByRole("textbox")).toHaveAttribute("data-chat-input-mode", "compact");
      expect(preventDefault).not.toHaveBeenCalled();
      expect(mockOnSendMessage).not.toHaveBeenCalled();
    });

    it.each(["Control", "Meta"] as const)("sends on %s+Enter", async (modifier) => {
      const user = userEvent.setup();
      mockUseMediaQuery.mockReturnValue(false);

      render(<ChatInput {...defaultProps} inputValue="test" />);

      await user.click(screen.getByRole("textbox"));
      await user.keyboard(`{${modifier}>}{Enter}{/${modifier}}`);

      expect(mockOnSendMessage).toHaveBeenCalledOnce();
    });

    it("does not send while an IME composition is active", () => {
      mockUseMediaQuery.mockReturnValue(false);
      const preventDefault = vi.fn();

      render(<ChatInput {...defaultProps} inputValue="test" />);

      fireEvent.keyDown(screen.getByRole("textbox"), {
        key: "Enter",
        ctrlKey: true,
        isComposing: true,
        preventDefault,
      });

      expect(preventDefault).not.toHaveBeenCalled();
      expect(mockOnSendMessage).not.toHaveBeenCalled();
    });
  });

  describe("Input value control", () => {
    it("exposes a translated accessible name for the message input", () => {
      render(<ChatInput {...defaultProps} />);

      expect(screen.getByRole("textbox", { name: "Chat message" })).toBeInTheDocument();
      expect(screen.getByRole("button", { name: "Resize input" })).toBeInTheDocument();
    });

    it("allows the input to expand beyond the compact default height", () => {
      render(<ChatInput {...defaultProps} />);

      expect(screen.getByRole<HTMLTextAreaElement>("textbox").style.maxHeight).toBe("50vh");
    });

    it("displays input value correctly", () => {
      const testValue = "test input value";

      render(<ChatInput {...defaultProps} inputValue={testValue} />);

      const textarea = screen.getByRole<HTMLTextAreaElement>("textbox");
      expect(textarea.value).toBe(testValue);
    });

    it("triggers onInputChange callback on input changes", async () => {
      const user = userEvent.setup();

      render(<ChatInput {...defaultProps} />);

      const textarea = screen.getByRole("textbox");
      await user.type(textarea, "test");

      expect(mockOnInputChange).toHaveBeenCalled();
      expect(mockOnInputChange).toHaveBeenCalledTimes(4);
      // Each character input should trigger onInputChange
      expect(mockOnInputChange).toHaveBeenNthCalledWith(1, "t");
      expect(mockOnInputChange).toHaveBeenNthCalledWith(2, "e");
      expect(mockOnInputChange).toHaveBeenNthCalledWith(3, "s");
      expect(mockOnInputChange).toHaveBeenNthCalledWith(4, "t");
    });
  });

  describe("Paste handling", () => {
    const createPasteEvent = (text: string) => {
      const event = new Event("paste", { bubbles: true, cancelable: true });
      Object.defineProperty(event, "clipboardData", {
        value: {
          getData: vi.fn((type: string) => (type === "text/plain" ? text : "")),
        },
      });
      return event;
    };

    it("prevents default paste when onPasteText handles plain text", () => {
      const onPasteText = vi.fn().mockReturnValue(true);
      render(<ChatInput {...defaultProps} onPasteText={onPasteText} />);

      const textarea = screen.getByRole("textbox");
      const event = createPasteEvent("long pasted text");
      fireEvent(textarea, event);

      expect(onPasteText).toHaveBeenCalledWith("long pasted text");
      expect(event.defaultPrevented).toBe(true);
    });

    it("keeps default paste behavior when onPasteText declines plain text", () => {
      const onPasteText = vi.fn().mockReturnValue(false);
      render(<ChatInput {...defaultProps} onPasteText={onPasteText} />);

      const textarea = screen.getByRole("textbox");
      const event = createPasteEvent("short");
      fireEvent(textarea, event);

      expect(onPasteText).toHaveBeenCalledWith("short");
      expect(event.defaultPrevented).toBe(false);
    });
  });

  describe("Loading state disabled behavior", () => {
    it("keeps textarea editable when loading", () => {
      render(<ChatInput {...defaultProps} isLoading={true} />);

      const textarea = screen.getByRole("textbox");
      expect(textarea).not.toBeDisabled();
    });

    it("does not send message on Enter key when loading", async () => {
      const user = userEvent.setup();

      render(<ChatInput {...defaultProps} inputValue="test message" isLoading={true} />);

      const textarea = screen.getByRole("textbox");
      await user.click(textarea);
      await user.keyboard("{Enter}");

      expect(mockOnSendMessage).not.toHaveBeenCalled();
    });

    it("does not send message on Enter while preparation is busy", async () => {
      const user = userEvent.setup();

      render(<ChatInput {...defaultProps} inputValue="test message" isLoading={true} />);

      await user.click(screen.getByRole("textbox"));
      await user.keyboard("{Enter}");

      expect(mockOnSendMessage).not.toHaveBeenCalled();
    });
  });
});

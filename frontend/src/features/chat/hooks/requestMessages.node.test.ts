import { describe, expect, it } from "vitest";
import { extractDisplayText } from "@/features/chat/messages/components/messageItemUtils";
import { buildMessageId, buildSessionId } from "@/test/utils/semantic-type-builders";
import { HISTORY_MESSAGE_SELECTION } from "@/types/api/contracts.gen";
import type { ChatPromptConfig } from "@/types/api/types.gen";
import type { Message } from "@/types/chat";
import { buildRequestMessages, resolveContextSelection } from "../services/requestMessages";

const makeMessage = (role: Message["role"], textContent: string, id = `msg-${role}-${textContent}`): Message => ({
  id: buildMessageId(id),
  role,
  parts: [{ type: "text", text: textContent }],
  session_id: null,
  user_id: null,
  parent_chat_message_id: null,
  created_at: "2024-01-01T00:00:00Z",
  isStreaming: false,
});

const userMsg = (content: string, id?: string) => makeMessage("user", content, id);
const assistantMsg = (content: string, id?: string) => makeMessage("assistant", content, id);
const systemMsg = (content: string, id?: string) => makeMessage("system", content, id);

describe("buildRequestMessages", () => {
  describe("history trimming", () => {
    it("includes all messages when no limit", () => {
      const history = [userMsg("a"), assistantMsg("b"), userMsg("c"), assistantMsg("d")];
      const result = buildRequestMessages(history, userMsg("new"));
      expect(result).toHaveLength(5);
    });

    it("trims history to the last n messages when history_message_count is set", () => {
      const history = [userMsg("a", "h1"), assistantMsg("b", "h2"), userMsg("c", "h3"), assistantMsg("d", "h4")];
      const config: ChatPromptConfig = { history_message_count: 2 };
      const result = buildRequestMessages(history, userMsg("new"), config);
      expect(result).toHaveLength(3);
      expect(result[0].id).toBe(buildMessageId("h3"));
      expect(result[1].id).toBe(buildMessageId("h4"));
    });

    it("returns only the new message when history_message_count is 0", () => {
      const history = [userMsg("a"), assistantMsg("b")];
      const config: ChatPromptConfig = { history_message_count: 0 };
      const result = buildRequestMessages(history, userMsg("new"), config);
      expect(result).toHaveLength(1);
      expect(extractDisplayText(result[0])).toBe("new");
    });

    it("keeps all history without replacing it with a numeric sentinel", () => {
      const history = Array.from({ length: 10_001 }, (_, index) => userMsg(String(index), `history-${index}`));
      const result = buildRequestMessages(history, userMsg("new"));
      expect(result).toHaveLength(10_002);
      expect(result[0]?.id).toBe(buildMessageId("history-0"));
    });

    it("records only the selected persisted history IDs in conversation order", () => {
      const sessionId = buildSessionId("saved-session");
      const history = ["h1", "h2", "h3"].map((id) => ({ ...userMsg(id, id), session_id: sessionId }));
      const selection = resolveContextSelection(history, { history_message_count: 2 });
      expect(selection.contextSelection).toEqual({
        message_ids: [buildMessageId("h2"), buildMessageId("h3")],
        selected_message_count: 2,
      });
      expect(selection.historyMessages).toEqual(history.slice(1));
    });

    it("records current-only selection with no saved history IDs", () => {
      const sessionId = buildSessionId("saved-session");
      const history = [{ ...userMsg("old", "old"), session_id: sessionId }];
      expect(resolveContextSelection(history, { history_message_count: 0 }).contextSelection).toEqual({
        message_ids: [],
        selected_message_count: 0,
      });
    });

    it("uses only available saved messages when the requested last-N count is larger than history", () => {
      const sessionId = buildSessionId("saved-session");
      const history = ["h1", "h2"].map((id) => ({ ...userMsg(id, id), session_id: sessionId }));
      const selection = resolveContextSelection(history, { history_message_count: 5 });

      expect(selection.historyMessages).toEqual(history);
      expect(selection.contextSelection).toEqual({
        message_ids: [buildMessageId("h1"), buildMessageId("h2")],
        selected_message_count: 2,
      });
    });

    it("selects only complete user/assistant pairs and records only selected saved IDs", () => {
      const sessionId = buildSessionId("saved-session");
      const history = [
        { ...assistantMsg("orphan", "orphan"), session_id: sessionId },
        { ...userMsg("source 1", "user-1"), session_id: sessionId },
        { ...assistantMsg("translation 1", "assistant-1"), session_id: sessionId },
        { ...userMsg("unanswered source", "user-incomplete"), session_id: sessionId },
      ];
      const selection = resolveContextSelection(history, {
        history_message_count: 0,
        history_message_selection: HISTORY_MESSAGE_SELECTION.COMPLETED_USER_ASSISTANT_PAIRS,
      });

      expect(selection.historyMessages).toEqual(history.slice(1, 3));
      expect(selection.contextSelection).toEqual({
        message_ids: [buildMessageId("user-1"), buildMessageId("assistant-1")],
        selected_message_count: 2,
      });
    });

    it("counts temporary selected history without adding temporary IDs to saved provenance", () => {
      const history = [userMsg("temporary-1", "temporary-1"), assistantMsg("temporary-2", "temporary-2")];

      expect(resolveContextSelection(history, { history_message_count: 1 }).contextSelection).toEqual({
        message_ids: [],
        selected_message_count: 1,
      });
    });
  });

  describe("manual_prompt_template — before_user / after_user", () => {
    it("wraps user messages with before_user and after_user", () => {
      const config: ChatPromptConfig = {
        manual_prompt_template: { before_user: "<<", after_user: ">>" },
      };
      const result = buildRequestMessages([], userMsg("hello"), config);
      expect(result).toHaveLength(1);
      expect(result[0]).toMatchObject({ role: "user" });
      expect(extractDisplayText(result[0])).toBe("<<hello>>");
    });

    it("does not mutate original message object", () => {
      const original = userMsg("hello");
      const config: ChatPromptConfig = {
        manual_prompt_template: { before_user: "X" },
      };
      buildRequestMessages([], original, config);
      expect(extractDisplayText(original)).toBe("hello");
    });
  });

  describe("manual_prompt_template — after_user only", () => {
    it("wraps user messages with after_user when before_user is absent", () => {
      const config: ChatPromptConfig = {
        manual_prompt_template: { after_user: ">>" },
      };
      const result = buildRequestMessages([], userMsg("hello"), config);
      expect(result[0]).toMatchObject({ role: "user" });
      expect(extractDisplayText(result[0])).toBe("hello>>");
    });
  });

  describe("manual_prompt_template — before_system / after_system with existing system message", () => {
    it("wraps existing system message with before_system and after_system", () => {
      const config: ChatPromptConfig = {
        manual_prompt_template: { before_system: "<sys>", after_system: "</sys>" },
      };
      const result = buildRequestMessages([systemMsg("base prompt")], userMsg("hello"), config);
      const sys = result.find((m) => m.role === "system");
      expect(sys && extractDisplayText(sys)).toBe("<sys>base prompt</sys>");
    });
  });

  describe("manual_prompt_template — before_system inserts system message when none exists", () => {
    it("inserts before_system as a system message at the front when no system message is present", () => {
      const config: ChatPromptConfig = {
        manual_prompt_template: { before_system: "You are a helpful assistant." },
      };
      const result = buildRequestMessages([], userMsg("hi"), config);
      expect(result[0]).toMatchObject({ role: "system" });
      expect(extractDisplayText(result[0])).toBe("You are a helpful assistant.");
      expect(result[1]).toMatchObject({ role: "user" });
      expect(extractDisplayText(result[1])).toBe("hi");
    });

    it("inserts before_system before history messages", () => {
      const history = [userMsg("old", "h1"), assistantMsg("resp", "h2")];
      const config: ChatPromptConfig = {
        manual_prompt_template: { before_system: "SYSTEM" },
      };
      const result = buildRequestMessages(history, userMsg("new"), config);
      expect(result[0]).toMatchObject({ role: "system" });
      expect(extractDisplayText(result[0])).toBe("SYSTEM");
      expect(result[1].id).toBe(buildMessageId("h1"));
      expect(result[2].id).toBe(buildMessageId("h2"));
      expect(result[3]).toMatchObject({ role: "user" });
      expect(extractDisplayText(result[3])).toBe("new");
    });

    it("includes after_system in synthetic system message content", () => {
      const config: ChatPromptConfig = {
        manual_prompt_template: { before_system: "[sys]", after_system: "[/sys]" },
      };
      const result = buildRequestMessages([], userMsg("hi"), config);
      expect(result[0]).toMatchObject({ role: "system" });
      expect(extractDisplayText(result[0])).toBe("[sys][/sys]");
    });

    it("does NOT insert a synthetic system message when only after_system is set (no before_system)", () => {
      const config: ChatPromptConfig = {
        manual_prompt_template: { after_system: "[/sys]" },
      };
      const result = buildRequestMessages([], userMsg("hi"), config);
      expect(result.every((m) => m.role !== "system")).toBe(true);
    });

    it("does NOT insert a synthetic system message when before_system is empty", () => {
      const config: ChatPromptConfig = {
        manual_prompt_template: { before_system: "" },
      };
      const result = buildRequestMessages([], userMsg("hi"), config);
      expect(result.every((m) => m.role !== "system")).toBe(true);
    });

    it("does NOT insert a synthetic system message when an existing system message is present", () => {
      const config: ChatPromptConfig = {
        manual_prompt_template: { before_system: "SYS" },
      };
      const result = buildRequestMessages([systemMsg("existing", "s1")], userMsg("hi"), config);
      const systemMessages = result.filter((m) => m.role === "system");
      expect(systemMessages).toHaveLength(1);
      expect(systemMessages[0].id).toBe(buildMessageId("s1"));
      expect(extractDisplayText(systemMessages[0])).toBe("SYSexisting");
    });

    it("combined: before_system injected + before_user wrapping in the same request", () => {
      const config: ChatPromptConfig = {
        manual_prompt_template: {
          before_system: "Answer yes or no.",
          before_user: "=>",
        },
      };
      const result = buildRequestMessages([], userMsg("1+1=2 ?"), config);
      expect(result).toHaveLength(2);
      expect(result[0]).toMatchObject({ role: "system" });
      expect(extractDisplayText(result[0])).toBe("Answer yes or no.");
      expect(result[1]).toMatchObject({ role: "user" });
      expect(extractDisplayText(result[1])).toBe("=>1+1=2 ?");
    });
  });

  describe("manual_prompt_template — before_assistant", () => {
    it("appends before_assistant as a separate assistant message at the end", () => {
      const config: ChatPromptConfig = {
        manual_prompt_template: { before_assistant: "Let me think..." },
      };
      const result = buildRequestMessages([], userMsg("Q?"), config);
      const last = result.at(-1);
      expect(last).toMatchObject({ role: "assistant" });
      expect(last && extractDisplayText(last)).toBe("Let me think...");
    });

    it("does not append before_assistant when it is empty", () => {
      const config: ChatPromptConfig = {
        manual_prompt_template: { before_assistant: "" },
      };
      const result = buildRequestMessages([], userMsg("Q?"), config);
      expect(result.every((m) => m.role !== "assistant")).toBe(true);
    });
  });

  describe("message ordering with all template fields", () => {
    it("orders messages as: synthetic-system, history, new-user, before_assistant", () => {
      const config: ChatPromptConfig = {
        manual_prompt_template: {
          before_system: "SYS",
          before_user: "[U]",
          after_user: "[/U]",
          before_assistant: "[A]",
        },
      };
      const history = [userMsg("old", "h1"), assistantMsg("resp", "h2")];
      const result = buildRequestMessages(history, userMsg("new"), config);
      expect(result[0]).toMatchObject({ role: "system" });
      expect(extractDisplayText(result[0])).toBe("SYS");
      expect(result[1]).toMatchObject({ role: "user" });
      expect(extractDisplayText(result[1])).toBe("[U]old[/U]");
      expect(result[2]).toMatchObject({ role: "assistant" });
      expect(extractDisplayText(result[2])).toBe("resp");
      expect(result[3]).toMatchObject({ role: "user" });
      expect(extractDisplayText(result[3])).toBe("[U]new[/U]");
      expect(result[4]).toMatchObject({ role: "assistant" });
      expect(extractDisplayText(result[4])).toBe("[A]");
    });
  });
});

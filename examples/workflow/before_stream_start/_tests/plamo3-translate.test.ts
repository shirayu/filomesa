import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { afterEach, describe, expect, it, vi } from "vitest";
import { exportWorkflow, importWorkflow } from "@/features/chat/automation/importExport";
import { resolveWorkflowInputValues } from "@/features/chat/automation/inputValues";
import { applyBeforeStreamStartAutomation } from "@/features/chat/automation/runtime";
import { resolveTemplateValue } from "@/features/chat/automation/templating";
import type { BeforeStreamStartTriggerEvent, StepInput, WorkflowDefinition } from "@/features/chat/automation/types";
import { extractDisplayText } from "@/features/chat/messages/components/messageItemUtils";
import { hasAutoTitleOverrideCandidate } from "@/features/chat/services/autoTitleOverrideCandidate";
import { buildRequestMessages } from "@/features/chat/services/requestMessages";
import { resolveStreamPayload } from "@/features/chat/services/requestResolver";
import { buildMessageId, buildSessionId, buildWorkflowId } from "@/test/utils/semantic-type-builders";
import { HISTORY_MESSAGE_SELECTION } from "@/types/api/contracts.gen";
import { zChatTemplateKwargs } from "@/types/api/zod.gen";
import type { Message } from "@/types/chat";
import { trustedDurationMilliseconds, trustedWireModelId, trustedWorkflowRunId } from "@/types/semantic-types.gen";

const readJson = (path: string): Record<string, unknown> =>
  JSON.parse(readFileSync(resolve(process.cwd(), path), "utf8"));
const modelCard = readJson("examples/workflow/before_stream_start/_tests/plamo-3-translate-model-card.fixture");
const titleFixture = readJson("examples/workflow/before_stream_start/_tests/plamo3-translate-title.fixture.json");
const sample = readJson("examples/workflow/before_stream_start/plamo3-translate.json");

const getSampleWorkflow = (): WorkflowDefinition => {
  const workflow = { ...sample };
  delete workflow.preset_id;
  delete workflow.version;
  delete workflow.update_note;
  return importWorkflow(JSON.stringify(workflow));
};
const getStringArray = (value: unknown): string[] => {
  if (!Array.isArray(value) || value.some((entry) => typeof entry !== "string")) {
    throw new Error("model card language codes must be a string array");
  }
  return value.filter((entry): entry is string => typeof entry === "string");
};
const resolveOption = (value: unknown, input: StepInput): unknown => {
  return resolveTemplateValue(value as never, input);
};

describe("PLaMo 3 Translate workflow sample", () => {
  afterEach(() => vi.useRealTimers());

  it("matches the fixed model card language inventory and composer aliases", () => {
    const workflow = getSampleWorkflow();
    expect(Object.keys(workflow.inputs ?? {})).toEqual([
      "source_language",
      "target_language",
      "output_form",
      "context",
      "glossary",
      "history_mode",
      "title_strategy",
      "title_format",
    ]);
    const target = workflow.inputs?.target_language;
    expect(target?.type).toBe("select");
    if (target?.type !== "select") throw new Error("target_language must be a select input");
    expect(target.options.map((option) => option.value)).toEqual([
      "auto",
      ...getStringArray(modelCard.target_language_codes),
    ]);
    expect(workflow.composer_visibility).toEqual({ model_id_contains: ["plamo-3", "plamo3"] });
    const modelScopedEvents = workflow.events.filter((event) =>
      ["translate-before-stream", "include-translation-pairs", "current-input-only"].includes(event.id),
    );
    expect(modelScopedEvents).toHaveLength(3);
    for (const event of modelScopedEvents) {
      const when = event.when as { and?: unknown[]; or?: unknown[] };
      const modelCondition = event.id === "translate-before-stream" ? when : (when.and?.[1] as { or?: unknown[] });
      expect(modelCondition.or).toEqual([
        { in: ["plamo-3", { var: "event.chat.selected_model" }] },
        { in: ["plamo3", { var: "event.chat.selected_model" }] },
      ]);
    }
    const fixedTitleWhen = workflow.events.find((event) => event.id === "set-fixed-auto-title")?.when as {
      and?: unknown[];
    };
    expect(fixedTitleWhen.and).toContainEqual({
      or: [
        { in: ["plamo-3", { var: "event.chat.conversation_model" }] },
        { in: ["plamo3", { var: "event.chat.conversation_model" }] },
      ],
    });
    const source = workflow.inputs?.source_language;
    expect(source?.type).toBe("select");
    if (source?.type !== "select") throw new Error("source_language must be a select input");
    expect(source.default).toBe("");
    expect(source.options[0]).toEqual({ value: "", label: "Auto-detect" });
    expect(source.options.slice(1).map((option) => option.value)).toEqual(
      getStringArray(modelCard.target_language_codes),
    );
    expect(workflow.inputs?.output_form).toEqual({
      type: "select",
      label: "Japanese output style",
      default: "",
      options: [
        { value: "", label: "Default" },
        { value: "plain", label: "Plain" },
        { value: "polite", label: "Polite" },
      ],
      visible_if: { input: "target_language", equals: "ja" },
    });
    expect(workflow.inputs).toHaveProperty("context");
  });

  it("uses empty defaults for provider defaults and declares glossary rows", () => {
    const workflow = getSampleWorkflow();
    expect(workflow.inputs?.output_form?.default).toBe("");
    expect(workflow.inputs?.source_language?.default).toBe("");
    expect(workflow.inputs?.glossary?.type).toBe("rows");
    expect(workflow.inputs?.history_mode).toEqual({
      type: "select",
      label: "Conversation history",
      default: "current_input_only",
      options: [
        { value: "generation_parameters", label: "Use Generation parameters" },
        { value: "current_input_only", label: "Current input only" },
        { value: "translation_pairs", label: "Include translation pairs" },
      ],
    });
    expect(importWorkflow(exportWorkflow(workflow)).inputs?.history_mode).toEqual(workflow.inputs?.history_mode);
    expect(importWorkflow(exportWorkflow(workflow)).inputs).toEqual(workflow.inputs);
    expect(zChatTemplateKwargs.safeParse({ new_option: ["value", 2, true] }).success).toBe(true);
    expect(zChatTemplateKwargs.safeParse({ nested: { arbitrary: "object" } }).success).toBe(false);
  });

  it("uses fixed UTC-dated titles by default and supports saved format and strategy choices", async () => {
    const workflow: WorkflowDefinition = { ...getSampleWorkflow(), enabled: true };
    const strategy = workflow.inputs?.title_strategy;
    const format = workflow.inputs?.title_format;
    if (strategy?.type !== "select" || format?.type !== "text") {
      throw new Error("PLaMo sample must declare title strategy and format inputs");
    }
    expect(strategy.default).toBe(titleFixture.default_strategy);
    expect(format.default).toBe(titleFixture.default_format);
    expect(format.visible_if).toEqual({ input: "title_strategy", equals: "fixed" });
    expect(
      resolveWorkflowInputValues(workflow, { title_strategy: "fixed", title_format: "custom {date}" }),
    ).toMatchObject({
      title_strategy: "fixed",
      title_format: "custom {date}",
    });

    vi.useFakeTimers();
    vi.setSystemTime(new Date(titleFixture.utc_boundary_time as string));
    const defaultResult = await applyBeforeStreamStartAutomation({
      event: createBeforeStreamEvent(4, "auto"),
      workflows: [workflow],
    });
    expect(defaultResult.titleOverride).toBe(titleFixture.utc_boundary_title);

    const customWorkflow: WorkflowDefinition = {
      ...workflow,
      inputs: {
        ...workflow.inputs,
        title_strategy: { ...strategy, default: titleFixture.custom_strategy as string },
        title_format: { ...format, default: titleFixture.custom_format as string },
      },
    };
    const customResult = await applyBeforeStreamStartAutomation({
      event: createBeforeStreamEvent(4, "auto"),
      workflows: [customWorkflow],
    });
    expect(customResult.titleOverride).toBe(titleFixture.custom_title);

    const modelGeneratedWorkflow: WorkflowDefinition = {
      ...workflow,
      inputs: {
        ...workflow.inputs,
        title_strategy: { ...strategy, default: titleFixture.model_generated_strategy as string },
      },
    };
    const modelGeneratedResult = await applyBeforeStreamStartAutomation({
      event: createBeforeStreamEvent(4, "auto"),
      workflows: [modelGeneratedWorkflow],
    });
    expect(modelGeneratedResult.titleOverride).toBeNull();

    const manualResult = await applyBeforeStreamStartAutomation({
      event: createBeforeStreamEvent(4, "manual"),
      workflows: [workflow],
    });
    expect(manualResult.titleOverride).toBeNull();
  });

  it("keeps common history settings when selected and keeps explicit context independent", async () => {
    const workflow = getSampleWorkflow();
    const contextInput = workflow.inputs?.context;
    const historyInput = workflow.inputs?.history_mode;
    if (contextInput?.type !== "textarea" || historyInput?.type !== "select") {
      throw new Error("PLaMo sample must declare context and history mode inputs");
    }
    const resolvedWorkflow: WorkflowDefinition = {
      ...workflow,
      enabled: true,
      inputs: {
        ...workflow.inputs,
        context: { ...contextInput, default: "Keep this explicit context" },
        history_mode: { ...historyInput, default: "generation_parameters" },
      },
    };
    const event = createBeforeStreamEvent(4);

    const result = await applyBeforeStreamStartAutomation({ event, workflows: [resolvedWorkflow] });
    const requestMessages = buildRequestMessages(
      [
        makeHistoryMessage("user", "old source", "old-user"),
        makeHistoryMessage("assistant", "ancienne", "old-assistant"),
        makeHistoryMessage("user", "older source", "older-user"),
        makeHistoryMessage("assistant", "old translation", "older-assistant"),
      ],
      makeHistoryMessage("user", "current source", "current-user"),
      result.chatPromptConfig,
    );

    expect(result.chatPromptConfig).toEqual(event.event.chat.chat_prompt_config);
    expect(requestMessages.map((message) => [message.role, extractDisplayText(message)])).toEqual([
      ["user", "old source"],
      ["assistant", "ancienne"],
      ["user", "older source"],
      ["assistant", "old translation"],
      ["user", "current source"],
    ]);
    expect(result.providerRequestOptions?.chat_template_kwargs).toMatchObject({
      context: "Keep this explicit context",
    });
  });

  it.each([
    [0, [["user", "current source"]]],
    [
      1,
      [
        ["user", "unanswered source"],
        ["user", "current source"],
      ],
    ],
    [
      4,
      [
        ["assistant", "hello"],
        ["user", "thank you"],
        ["assistant", "thanks"],
        ["user", "unanswered source"],
        ["user", "current source"],
      ],
    ],
    [
      null,
      [
        ["user", "hello"],
        ["assistant", "hello"],
        ["user", "thank you"],
        ["assistant", "thanks"],
        ["user", "unanswered source"],
        ["user", "current source"],
      ],
    ],
  ] as const)("uses Generation parameters history count %s unchanged", async (historyCount, expected) => {
    const sampleWorkflow = getSampleWorkflow();
    const historyInput = sampleWorkflow.inputs?.history_mode;
    if (historyInput?.type !== "select") throw new Error("PLaMo sample must declare a history mode input");
    const workflow: WorkflowDefinition = {
      ...sampleWorkflow,
      enabled: true,
      inputs: {
        ...sampleWorkflow.inputs,
        history_mode: { ...historyInput, default: "generation_parameters" },
      },
    };
    const event = createBeforeStreamEvent(historyCount);
    const result = await applyBeforeStreamStartAutomation({ event, workflows: [workflow] });
    const requestMessages = buildRequestMessages(
      [
        makeHistoryMessage("user", "hello", "common-user-1"),
        makeHistoryMessage("assistant", "hello", "common-assistant-1"),
        makeHistoryMessage("user", "thank you", "common-user-2"),
        makeHistoryMessage("assistant", "thanks", "common-assistant-2"),
        makeHistoryMessage("user", "unanswered source", "common-user-incomplete"),
      ],
      makeHistoryMessage("user", "current source", "common-current-user"),
      result.chatPromptConfig,
    );

    expect(result.chatPromptConfig).toEqual(event.event.chat.chat_prompt_config);
    expect(requestMessages.map((message) => [message.role, extractDisplayText(message)])).toEqual(expected);
  });

  it("uses all active-branch history pairs when enabled, regardless of the common history count", async () => {
    const sampleWorkflow = getSampleWorkflow();
    const historyInput = sampleWorkflow.inputs?.history_mode;
    if (historyInput?.type !== "select") throw new Error("history mode must be a select input");
    const workflow: WorkflowDefinition = {
      ...sampleWorkflow,
      enabled: true,
      inputs: {
        ...sampleWorkflow.inputs,
        history_mode: { ...historyInput, default: "translation_pairs" },
      },
    };
    const history = [
      makeHistoryMessage("user", "hello", "history-user-1"),
      makeHistoryMessage("assistant", "hello", "history-assistant-1"),
      makeHistoryMessage("user", "thank you", "history-user-2"),
      makeHistoryMessage("assistant", "thanks", "history-assistant-2"),
      makeHistoryMessage("user", "unanswered source", "history-user-incomplete"),
    ];
    const expected = [
      ["user", "hello"],
      ["assistant", "hello"],
      ["user", "thank you"],
      ["assistant", "thanks"],
      ["user", "current source"],
    ];

    for (const commonHistoryCount of [0, 1, 2, 4, null]) {
      const event = createBeforeStreamEvent(commonHistoryCount);
      const result = await applyBeforeStreamStartAutomation({ event, workflows: [workflow] });
      const requestMessages = buildRequestMessages(
        history,
        makeHistoryMessage("user", "current source", "current-user"),
        result.chatPromptConfig,
      );
      const savedSessionId = buildSessionId("saved-session");
      const savedRequestMessages = buildRequestMessages(
        history.map((message) => ({ ...message, session_id: savedSessionId })),
        { ...makeHistoryMessage("user", "current source", "saved-current-user"), session_id: savedSessionId },
        result.chatPromptConfig,
      );

      expect(result.chatPromptConfig?.history_message_count).toBeNull();
      expect(result.chatPromptConfig?.history_message_selection).toBe(
        HISTORY_MESSAGE_SELECTION.COMPLETED_USER_ASSISTANT_PAIRS,
      );
      expect(requestMessages.map((message) => [message.role, extractDisplayText(message)])).toEqual(expected);
      expect(savedRequestMessages.map((message) => [message.role, extractDisplayText(message)])).toEqual(expected);
      expect(result.providerRequestOptions?.chat_template_kwargs).toBeDefined();
    }
  });

  it.each(["generation_parameters", "current_input_only", "translation_pairs"] as const)(
    "does not apply PLaMo patches to another model in %s mode",
    async (historyMode) => {
      const workflow = getSampleWorkflow();
      const historyInput = workflow.inputs?.history_mode;
      if (historyInput?.type !== "select") throw new Error("history mode must be a select input");
      const enabledWorkflow: WorkflowDefinition = {
        ...workflow,
        enabled: true,
        inputs: { ...workflow.inputs, history_mode: { ...historyInput, default: historyMode } },
      };
      const result = await applyBeforeStreamStartAutomation({
        event: createBeforeStreamEvent(1, "auto", "gpt-4o-mini"),
        workflows: [enabledWorkflow],
      });

      expect(result.chatPromptConfig?.history_message_count).toBe(1);
      expect(result.chatPromptConfig?.history_message_selection).toBeUndefined();
      expect(result.providerRequestOptions).toBeNull();
    },
  );

  it("keeps the composer history count in the final request resolver for another model", async () => {
    const history = [makeHistoryMessage("user", "prior", "resolver-history")];
    const current = makeHistoryMessage("user", "current", "resolver-current");
    const result = await resolveStreamPayload(
      {
        chatParams: {},
        chatPromptConfig: { history_message_count: 1 },
        requestMessages: [...history, current],
        requestBuilder: { historyMessages: history, latestMessage: current },
        automationWorkflows: [{ ...getSampleWorkflow(), enabled: true }],
      },
      createBeforeStreamEvent(1, "auto", "gpt-4o-mini"),
    );
    expect(result.effectiveChatPromptConfig?.history_message_count).toBe(1);
    expect(result.providerRequestOptions).toBeNull();
  });

  it.each([
    ["plamo-3-translate-31b", "plamo-3"],
    ["local/plamo3-translate", "plamo3"],
  ])("keeps model-specific options for alias %s", async (modelId) => {
    const sampleWorkflow = getSampleWorkflow();
    const historyInput = sampleWorkflow.inputs?.history_mode;
    if (historyInput?.type !== "select") throw new Error("history mode must be a select input");
    const workflow: WorkflowDefinition = {
      ...sampleWorkflow,
      enabled: true,
      inputs: {
        ...sampleWorkflow.inputs,
        history_mode: { ...historyInput, default: "translation_pairs" },
      },
    };
    const result = await applyBeforeStreamStartAutomation({
      event: createBeforeStreamEvent(4, "auto", modelId),
      workflows: [workflow],
    });
    expect(result.providerRequestOptions?.chat_template_kwargs).toBeDefined();
    expect(result.chatPromptConfig?.history_message_count).toBeNull();
    expect(result.chatPromptConfig?.history_message_selection).toBe(
      HISTORY_MESSAGE_SELECTION.COMPLETED_USER_ASSISTANT_PAIRS,
    );
  });

  it.each([
    ["plamo-3-translate-31b", "plamo-3-translate-8b", true],
    ["plamo-3-translate-31b", "gpt-4o", true],
    ["gpt-4o", "plamo-3-translate-31b", false],
    ["gpt-4o", "gpt-4o-mini", false],
  ] as const)(
    "scopes the fixed auto-title to conversation model %s when title model is %s",
    async (conversationModel, titleModel, expected) => {
      const workflow: WorkflowDefinition = { ...getSampleWorkflow(), enabled: true };
      const messages = [makeHistoryMessage("user", "Translate this", "title-candidate")];
      const candidate = hasAutoTitleOverrideCandidate({
        messages,
        prompt: "",
        automationWorkflows: [workflow],
        titleGenerationMediaEnabled: false,
        contextMaxChars: 4000,
        conversationModel: trustedWireModelId(conversationModel),
      });
      const generated = await applyBeforeStreamStartAutomation({
        event: createBeforeStreamEvent(4, "auto", titleModel, conversationModel),
        workflows: [workflow],
      });

      expect(candidate).toBe(expected);
      expect(generated.titleOverride !== null).toBe(expected);
    },
  );

  it("sends only the current user message when the history toggle is off", async () => {
    const workflow = getSampleWorkflow();
    const historyInput = workflow.inputs?.history_mode;
    if (historyInput?.type !== "select") throw new Error("history mode must be a select input");
    const disabledWorkflow: WorkflowDefinition = {
      ...workflow,
      enabled: true,
      inputs: { ...workflow.inputs, history_mode: { ...historyInput, default: "current_input_only" } },
    };
    const result = await applyBeforeStreamStartAutomation({
      event: createBeforeStreamEvent(4),
      workflows: [disabledWorkflow],
    });
    const requestMessages = buildRequestMessages(
      [
        makeHistoryMessage("user", "old source", "old-user"),
        makeHistoryMessage("assistant", "ancienne", "old-assistant"),
      ],
      makeHistoryMessage("user", "current source", "current-user"),
      result.chatPromptConfig,
    );

    expect(result.chatPromptConfig?.history_message_count).toBe(0);
    expect(result.chatPromptConfig?.history_message_selection).toBeNull();
    expect(requestMessages.map((message) => [message.role, extractDisplayText(message)])).toEqual([
      ["user", "current source"],
    ]);
  });

  it("serializes the prompt in the model card's system-message syntax", () => {
    const workflow = getSampleWorkflow();
    const translationEvent = workflow.events.find((event) => event.id === "translate-before-stream");
    const firstStep = translationEvent?.steps[0];
    const kwargs = firstStep?.params?.chat_template_kwargs;
    expect(kwargs).toBeDefined();
    if (!kwargs || Array.isArray(kwargs) || typeof kwargs !== "object") {
      throw new Error("sample must define chat template options");
    }
    const input: StepInput = {
      workflow: {
        id: buildWorkflowId("plamo-translate-test"),
        name: workflow.name,
        run_id: trustedWorkflowRunId("plamo-run-test"),
        trigger: "trigger.chat.before_stream_start",
      },
      event: { chat: { selected_model: "plamo-3-translate-31b" }, request: { message_count: 1 } },
      vars: {},
      inputs: {
        target_language: "ja",
        source_language: "",
        output_form: "",
        context: "",
        glossary: [
          { source: "dashboard", target: "dashboard" },
          { source: "project", target: "project" },
        ],
      },
      step_result: {},
      runtime: {
        now: "2026-11-10T00:00:00Z",
        timeout_ms: trustedDurationMilliseconds(1000),
        max_tokens_budget: 100,
        llm_call_budget: 1,
      },
    };

    expect(resolveOption(kwargs.target_lang, input)).toBe("ja");
    expect(resolveOption(kwargs.source_lang, input)).toBe("");
    expect(resolveOption(kwargs.form, input)).toBe("");
    expect(resolveOption(kwargs.context, input)).toBe("");
    expect(resolveOption(kwargs.glossary, input)).toEqual([
      { source: "dashboard", target: "dashboard" },
      { source: "project", target: "project" },
    ]);
    expect(modelCard.expected_chat_template_kwargs).toEqual({
      target_lang: "ja",
      glossary: [
        { source: "dashboard", target: "dashboard" },
        { source: "project", target: "project" },
      ],
    });
    expect(modelCard.source_revision).toBe("a634a56");
  });
});

const createBeforeStreamEvent = (
  historyMessageCount: number | null,
  titleMode: "auto" | "manual" = "auto",
  titleModel = "plamo-3-translate-31b",
  conversationModel = titleModel,
): BeforeStreamStartTriggerEvent => ({
  trigger: "trigger.chat.before_stream_start",
  event: {
    chat: {
      selected_model: trustedWireModelId(titleModel),
      conversation_model: trustedWireModelId(conversationModel),
      chat_params: {},
      chat_prompt_config: { history_message_count: historyMessageCount },
    },
    request: {
      messages: [],
      assistant_message_id: "assistant-1",
      regenerating_source_message_id: null,
      continuation_source_message_id: null,
      has_initial_content: false,
      source: {
        kind: "conversation_title_generate",
        message_id: null,
        mode: titleMode,
      },
    },
  },
});

const makeHistoryMessage = (role: Message["role"], content: string, id: string): Message => ({
  id: buildMessageId(id),
  role,
  parts: [{ type: "text", text: content }],
  session_id: null,
  user_id: null,
  parent_chat_message_id: null,
  created_at: "2026-11-12T00:00:00Z",
  isStreaming: false,
});

import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { afterEach, describe, expect, it, vi } from "vitest";
import { exportWorkflow, importWorkflow } from "@/features/chat/automation/importExport";
import { resolveWorkflowInputValues } from "@/features/chat/automation/inputValues";
import { applyBeforeStreamStartAutomation } from "@/features/chat/automation/runtime";
import type { BeforeStreamStartTriggerEvent, WorkflowDefinition } from "@/features/chat/automation/types";
import { isWorkflowVisibleForComposer } from "@/features/chat/automation/workflowComposerVisibility";
import { extractDisplayText } from "@/features/chat/messages/components/messageItemUtils";
import { buildRequestMessages } from "@/features/chat/services/requestMessages";
import { buildMessageId } from "@/test/utils/semantic-type-builders";
import type { Message } from "@/types/chat";
import { trustedWireModelId } from "@/types/semantic-types.gen";

const readJson = (path: string): Record<string, unknown> =>
  JSON.parse(readFileSync(resolve(process.cwd(), path), "utf8"));
const sample = readJson("examples/workflow/before_stream_start/hymt3-translate.json");
const modelCard = readJson("examples/workflow/before_stream_start/_tests/hymt3-translate-model-card.fixture.json");

const getSampleWorkflow = (): WorkflowDefinition => {
  const workflow = { ...sample };
  delete workflow.preset_id;
  delete workflow.version;
  delete workflow.update_note;
  return importWorkflow(JSON.stringify(workflow));
};

const getStringArray = (value: unknown): string[] => {
  if (!Array.isArray(value) || value.some((entry) => typeof entry !== "string")) {
    throw new Error("model card language names must be a string array");
  }
  return value as string[];
};

const getRecord = (value: unknown): Record<string, unknown> => {
  if (value === null || typeof value !== "object" || Array.isArray(value)) {
    throw new Error("model card fixture section must be an object");
  }
  return value as Record<string, unknown>;
};

const withInputs = (workflow: WorkflowDefinition, values: Record<string, string>): WorkflowDefinition => ({
  ...workflow,
  enabled: true,
  inputs: Object.fromEntries(
    Object.entries(workflow.inputs ?? {}).map(([name, input]) => [
      name,
      { ...input, default: values[name] ?? input.default },
    ]),
  ) as WorkflowDefinition["inputs"],
});

const createBeforeStreamEvent = (
  model: string,
  historyMessageCount?: number | null,
): BeforeStreamStartTriggerEvent => ({
  trigger: "trigger.chat.before_stream_start",
  event: {
    chat: {
      selected_model: trustedWireModelId(model),
      conversation_model: trustedWireModelId(model),
      chat_params: {},
      chat_prompt_config: historyMessageCount === undefined ? {} : { history_message_count: historyMessageCount },
    },
    request: {
      messages: [],
      assistant_message_id: "assistant-1",
      regenerating_source_message_id: null,
      continuation_source_message_id: null,
      has_initial_content: false,
      source: { kind: "chat_input", message_id: null, mode: null },
    },
  },
});

const createTitleGenerateEvent = (model: string, mode: "auto" | "manual" = "auto"): BeforeStreamStartTriggerEvent => {
  const baseEvent = createBeforeStreamEvent(model);
  return {
    ...baseEvent,
    event: {
      ...baseEvent.event,
      request: {
        ...baseEvent.event.request,
        source: { kind: "conversation_title_generate", message_id: null, mode },
      },
    },
  };
};

const makeMessage = (role: Message["role"], text: string, id: string): Message => ({
  id: buildMessageId(id),
  role,
  parts: [{ type: "text", text }],
  session_id: null,
  user_id: null,
  parent_chat_message_id: null,
  created_at: "2026-11-24T00:00:00Z",
  isStreaming: false,
});

describe("Hy-MT3 translation workflow sample", () => {
  afterEach(() => vi.useRealTimers());

  it("matches the pinned model card language list and is visible for Hy-MT3 model variants", () => {
    const workflow = getSampleWorkflow();
    const target = workflow.inputs?.target_language;
    expect(target?.type).toBe("select");
    if (target?.type !== "select") throw new Error("target_language must be a select input");
    expect(target.label).toBe("Target language");
    expect(target.default).toBe("Japanese");
    expect(target.options.map((option) => option.value)).toEqual(getStringArray(modelCard.target_language_names));
    expect(target.options.map((option) => option.label)).toEqual(getStringArray(modelCard.target_language_names));
    expect(modelCard.source_revision).toBe("43ee559dfa6c8e863267742f99e100135f4e3050");
    expect(workflow.composer_visibility).toEqual({
      model_id_contains: ["hy-mt3"],
    });
    for (const model of [
      "tencent/Hy-MT3-1.8B-GGUF",
      "tencent/Hy-MT3-7B-GGUF",
      "tencent/Hy-MT3-30B-A3B-GGUF",
      "tencent/hy-mt3-7b-q4",
      "provider/Hy-MT3-7B-Q4",
    ]) {
      expect(isWorkflowVisibleForComposer({ ...workflow, enabled: true }, model)).toBe(true);
    }
    for (const model of ["provider/other-translator"]) {
      expect(isWorkflowVisibleForComposer({ ...workflow, enabled: true }, model)).toBe(false);
    }
  });

  it("declares seven official instruction modes and scopes their extra inputs", () => {
    const workflow = getSampleWorkflow();
    expect(getStringArray(modelCard.instruction_modes)).toEqual([
      "default_translation",
      "terminology",
      "style",
      "personalization",
      "delimiters",
      "structured_data",
      "structured_data_context",
    ]);
    const task = workflow.inputs?.translation_task;
    expect(task?.type).toBe("select");
    if (task?.type !== "select") throw new Error("translation_task must be a select input");
    expect(task.default).toBe("default_translation");
    expect(task.options.map((option) => option.value)).toEqual([
      "default_translation",
      "terminology",
      "style",
      "personalization",
      "delimiters",
      "structured_data",
      "structured_data_context",
    ]);
    expect(resolveWorkflowInputValues(workflow).target_language).toBe("Japanese");
    expect(workflow.inputs?.terminology_pairs).toMatchObject({
      type: "textarea",
      label: "Terminology pairs",
      max_length: 10000,
      visible_if: { input: "translation_task", equals: "terminology" },
    });
    expect(workflow.inputs?.target_style).toMatchObject({
      type: "text",
      label: "Target style",
      max_length: 1000,
      visible_if: { input: "translation_task", equals: "style" },
    });
    expect(workflow.inputs?.user_preferences).toMatchObject({
      type: "textarea",
      label: "User preferences",
      max_length: 2000,
      visible_if: { input: "translation_task", equals: "personalization" },
    });
    expect(workflow.inputs?.format_type).toMatchObject({
      type: "text",
      label: "Data format",
      default: "JSON",
      max_length: 128,
      visible_if: { input: "translation_task", equals: "structured_data" },
    });
    expect(workflow.inputs?.background_text).toMatchObject({
      type: "textarea",
      label: "Background information",
      max_length: 4000,
      visible_if: { input: "translation_task", equals: "structured_data_context" },
    });
  });

  it("round-trips the history mode input and defaults to the current input", () => {
    const workflow = getSampleWorkflow();
    expect(workflow.inputs?.history_mode).toEqual({
      type: "select",
      label: "Conversation history",
      default: "current_input_only",
      options: [
        { value: "generation_parameters", label: "Use Generation parameters" },
        { value: "previous_message_only", label: "Only the previous message" },
        { value: "current_input_only", label: "Current input only" },
      ],
    });
    expect(importWorkflow(exportWorkflow(workflow)).inputs?.history_mode).toEqual(workflow.inputs?.history_mode);
  });

  it("uses a configurable fixed UTC-dated title for automatic Hy-MT3 titles", async () => {
    const workflow = getSampleWorkflow();
    const strategy = workflow.inputs?.title_strategy;
    const format = workflow.inputs?.title_format;
    if (strategy?.type !== "select" || format?.type !== "text") {
      throw new Error("Hy-MT3 sample must declare title strategy and format inputs");
    }
    expect(strategy.default).toBe("fixed");
    expect(format).toMatchObject({
      label: "Fixed title format",
      default: "Translation {date}",
      visible_if: { input: "title_strategy", equals: "fixed" },
    });
    expect(importWorkflow(exportWorkflow(workflow)).inputs?.title_format).toEqual(format);

    vi.useFakeTimers();
    vi.setSystemTime(new Date("2026-11-25T23:30:00-02:00"));
    const defaultResult = await applyBeforeStreamStartAutomation({
      event: createTitleGenerateEvent("tencent/Hy-MT3-7B-GGUF"),
      workflows: [{ ...workflow, enabled: true }],
    });
    expect(defaultResult.titleOverride).toBe("Translation 2026-11-26");

    const customWorkflow = withInputs(workflow, {
      title_strategy: "fixed",
      title_format: "Hy-MT3 {date}",
    });
    const customResult = await applyBeforeStreamStartAutomation({
      event: createTitleGenerateEvent("tencent/Hy-MT3-7B-GGUF"),
      workflows: [customWorkflow],
    });
    expect(customResult.titleOverride).toBe("Hy-MT3 2026-11-26");

    const modelGeneratedWorkflow: WorkflowDefinition = {
      ...workflow,
      inputs: {
        ...workflow.inputs,
        title_strategy: { ...strategy, default: "model_generated" },
      },
    };
    const modelGeneratedResult = await applyBeforeStreamStartAutomation({
      event: createTitleGenerateEvent("tencent/Hy-MT3-7B-GGUF"),
      workflows: [{ ...modelGeneratedWorkflow, enabled: true }],
    });
    expect(modelGeneratedResult.titleOverride).toBeNull();

    const manualResult = await applyBeforeStreamStartAutomation({
      event: createTitleGenerateEvent("tencent/Hy-MT3-7B-GGUF", "manual"),
      workflows: [{ ...workflow, enabled: true }],
    });
    expect(manualResult.titleOverride).toBeNull();
  });

  it.each([
    ["default_translation", "default_translation", { target_language: "Japanese" }],
    ["terminology", "terminology", { target_language: "French", terminology_pairs: "hello translates to bonjour" }],
    ["style", "style", { target_language: "German", target_style: "formal" }],
    ["personalization", "personalization", { target_language: "Japanese", user_preferences: "Use concise wording." }],
    ["delimiters", "delimiters", { target_language: "English" }],
    ["structured_data", "structured_data", { target_language: "Spanish", format_type: "JSON" }],
    [
      "structured_data_context",
      "structured_data_context",
      { target_language: "Italian", background_text: "The product is a bicycle." },
    ],
  ])("applies the %s official prompt through runtime template expansion", async (mode, fixtureKey, values) => {
    const workflow = withInputs(getSampleWorkflow(), { ...values, translation_task: mode });
    const result = await applyBeforeStreamStartAutomation({
      event: createBeforeStreamEvent("tencent/Hy-MT3-7B-GGUF"),
      workflows: [workflow],
    });
    const promptTemplates = getRecord(modelCard.prompts);
    const beforeKey = mode === "personalization" ? "personalization_before_user" : fixtureKey;
    const render = (value: unknown): string =>
      String(value)
        .replaceAll("[[CURRENT_USER_MESSAGE]]", "")
        .replaceAll(/{{ inputs\.([a-z_]+) }}/g, (_, name: string) => values[name] ?? "");
    const template = result.chatPromptConfig?.manual_prompt_template;
    expect(template?.before_user).toBe(render(promptTemplates[beforeKey]));
    if (mode === "personalization") {
      expect(template?.after_user).toBe(render(promptTemplates.personalization_after_user));
    } else {
      expect(template?.after_user ?? "").toBe("");
    }
    expect(JSON.stringify(template)).not.toContain("[[CURRENT_USER_MESSAGE]]");
  });

  it("wraps earlier user history and the current source with the selected prompt template", async () => {
    const workflow = withInputs(getSampleWorkflow(), {
      translation_task: "default_translation",
      history_mode: "generation_parameters",
    });
    const result = await applyBeforeStreamStartAutomation({
      event: createBeforeStreamEvent("tencent/hy-mt3-7b-q4"),
      workflows: [workflow],
    });
    const messages = buildRequestMessages(
      [
        makeMessage("user", "Earlier source", "earlier-user"),
        makeMessage("assistant", "Earlier reply", "earlier-assistant"),
      ],
      makeMessage("user", "Current source", "current-user"),
      result.chatPromptConfig,
    );
    expect(messages.map((message) => [message.role, extractDisplayText(message)])).toEqual([
      [
        "user",
        "Translate the following text into Japanese. Note that you should only output the translated result without any additional explanation:\n\nEarlier source",
      ],
      ["assistant", "Earlier reply"],
      [
        "user",
        "Translate the following text into Japanese. Note that you should only output the translated result without any additional explanation:\n\nCurrent source",
      ],
    ]);
  });

  it.each([
    ["generation_parameters", 2, 2, 3, true, true],
    ["previous_message_only", 2, 1, 2, false, true],
    ["current_input_only", 2, 0, 1, false, false],
  ] as const)(
    "applies %s to the request history",
    async (historyMode, composerCount, expectedCount, expectedMessageCount, includesEarlierUser, includesEarlierAssistant) => {
      const workflow = withInputs(getSampleWorkflow(), {
        history_mode: historyMode,
        translation_task: "default_translation",
      });
      const result = await applyBeforeStreamStartAutomation({
        event: createBeforeStreamEvent("tencent/Hy-MT3-7B-GGUF", composerCount),
        workflows: [workflow],
      });
      const messages = buildRequestMessages(
        [
          makeMessage("user", "Earlier user", "history-user"),
          makeMessage("assistant", "Earlier assistant", "history-assistant"),
        ],
        makeMessage("user", "Current source", "current-user"),
        result.chatPromptConfig,
      );

      expect(result.chatPromptConfig?.history_message_count).toBe(
        historyMode === "generation_parameters" ? composerCount : expectedCount,
      );
      expect(messages).toHaveLength(expectedMessageCount);
      expect(messages.some((message) => extractDisplayText(message).includes("Earlier user"))).toBe(
        includesEarlierUser,
      );
      expect(messages.some((message) => extractDisplayText(message) === "Earlier assistant")).toBe(
        includesEarlierAssistant,
      );
      expect(extractDisplayText(messages[messages.length - 1]!)).toContain("Current source");
    },
  );

  it.each(["previous_message_only", "current_input_only"] as const)(
    "does not apply the %s history patch to another model",
    async (historyMode) => {
      const workflow = withInputs(getSampleWorkflow(), { history_mode: historyMode });
      const result = await applyBeforeStreamStartAutomation({
        event: createBeforeStreamEvent("provider/other-translator", 2),
        workflows: [workflow],
      });
      expect(result.chatPromptConfig?.history_message_count).toBe(2);
    },
  );

  it.each([
    [
      "personalization",
      { target_language: "Japanese", user_preferences: "Use concise wording." },
      "[Source Text]\nSRC\n\n[Translation Tasks]\nUse concise wording.\nTranslate the [Source Text] into Japanese.",
    ],
    [
      "structured_data",
      { target_language: "Spanish", format_type: "JSON" },
      "### Task\nTranslate the user-facing text within the following JSON data into Spanish.\n\n### Strict Rules\n1. Structure Preservation: You MUST preserve the original JSON data structure, nesting, hierarchy, and indentation exactly as they are.\n2. Selective Translation: Translate ONLY the visible, user-facing text content/values.\n3. Strict Non-Translation: NEVER translate or alter code tags, keys, properties, object names, or variable placeholders. Leave them exactly in their original English/code form.\n\n### Source Data\nSRC",
    ],
  ])("sends the pinned README layout for the full %s request text", async (mode, values, expected) => {
    // Literal expectations are transcribed from the pinned README table (<br><br> = blank line).
    const workflow = withInputs(getSampleWorkflow(), { ...values, translation_task: mode });
    const result = await applyBeforeStreamStartAutomation({
      event: createBeforeStreamEvent("tencent/Hy-MT3-7B-GGUF"),
      workflows: [workflow],
    });
    const messages = buildRequestMessages([], makeMessage("user", "SRC", "current-user"), result.chatPromptConfig);
    expect(extractDisplayText(messages[0])).toBe(expected);
  });

  it.each([
    ["hy-mt3-1.8b-gguf", "1.8b_and_7b"],
    ["tencent/hy-mt3-7b-q4", "1.8b_and_7b"],
    ["hy-mt3-30b-a3b-gguf", "30b_a3b"],
  ])("emits the model-card sampling patch for %s", async (model, fixtureKey) => {
    const workflow = withInputs(getSampleWorkflow(), { translation_task: "default_translation" });
    const result = await applyBeforeStreamStartAutomation({
      event: createBeforeStreamEvent(model),
      workflows: [workflow],
    });
    const expected = getRecord(getRecord(modelCard.sampling)[fixtureKey]);
    expect(result.chatParams).toMatchObject({
      temperature: expected.temperature,
      top_p: expected.top_p,
      top_k: expected.top_k,
      repetition_penalty: expected.repetition_penalty,
      max_tokens: expected.max_tokens,
    });
  });

  it("leaves sampling unchanged for an unrecognized Hy-MT3 size", async () => {
    const workflow = withInputs(getSampleWorkflow(), { translation_task: "default_translation" });
    const result = await applyBeforeStreamStartAutomation({
      event: createBeforeStreamEvent("provider/Hy-MT3-unknown-size"),
      workflows: [workflow],
    });
    expect(result.chatParams).toEqual({});
  });
});

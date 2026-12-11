import { PERSISTED_MUTATION_STEP_KIND } from "@/types/api/contracts.gen";
import type { Message } from "@/types/chat";
import { createAssistantMessage, createTemporaryMessageId } from "@/types/chat";
import {
  BEFORE_STREAM_START_REQUEST_SOURCE_KIND,
  USER_MESSAGE_SUBMITTED_SOURCE_KIND,
} from "@/types/workflow/contracts.gen";
import type { SendMessageResult, SendMessageWithAutomationInput } from "./useChatFacade.sendMessage.types";
import { PERSISTED_ACTION_KIND, streamFinalStateToPersistedActionResult } from "./useChatPersistedActionOutcome";

type GeneratingSendInput = SendMessageWithAutomationInput & { userMessage: Message };

const waitForAutomationPreparation = async (
  automationPromise: Promise<void>,
  signal: AbortSignal | undefined,
): Promise<"completed" | "failed" | "aborted"> => {
  if (!signal)
    return automationPromise.then(
      () => "completed",
      () => "failed",
    );
  if (signal.aborted) return "aborted";
  let removeAbortListener = () => {};
  const aborted = new Promise<"aborted">((resolve) => {
    const onAbort = () => resolve("aborted");
    signal.addEventListener("abort", onAbort, { once: true });
    removeAbortListener = () => signal.removeEventListener("abort", onAbort);
  });
  try {
    return await Promise.race([
      automationPromise.then(
        () => "completed" as const,
        () => "failed" as const,
      ),
      aborted,
    ]);
  } finally {
    removeAbortListener();
  }
};

const discardPreparingSend = async (
  input: GeneratingSendInput,
  isCurrent: () => boolean,
  reason: "canceled" | "failed",
): Promise<void> => {
  if (!isCurrent()) return;
  if (input.userMessage.id) input.removeMessage?.(input.userMessage.id);
  try {
    await input.onPreparationCanceled?.(reason);
  } catch {
    // Recovery and draft owners retain their own failure state.
  }
};

const prepareUserMessage = async (
  input: GeneratingSendInput,
  isCurrent: () => boolean,
): Promise<"completed" | "failed" | "canceled"> => {
  const isCanceled = () => input.preparationSignal?.aborted === true || !isCurrent();
  if (isCanceled()) return "canceled";
  if (!input.hasUserMessageSubmittedAutomation) return "completed";

  let automationPromise: Promise<void>;
  try {
    const source = { kind: USER_MESSAGE_SUBMITTED_SOURCE_KIND.CHAT_INPUT, messageId: null };
    automationPromise = input.preparationSignal
      ? input.triggerUserMessageSubmitted(input.userMessage, source, input.preparationSignal)
      : input.triggerUserMessageSubmitted(input.userMessage, source);
  } catch {
    return "failed";
  }
  void automationPromise.then(
    () => {
      if (isCanceled()) void input.onLatePreparationSettled?.();
    },
    () => {
      if (isCanceled()) void input.onLatePreparationSettled?.();
    },
  );
  const result = await waitForAutomationPreparation(automationPromise, input.preparationSignal);
  if (result === "aborted" || isCanceled()) {
    await discardPreparingSend(input, isCurrent, "canceled");
    return "canceled";
  }
  if (result === "failed") {
    return "failed";
  }
  return "completed";
};

export const executeGeneratingSend = async (input: GeneratingSendInput): Promise<SendMessageResult> => {
  const isCurrent = () => input.isPreparationCurrent?.() ?? true;
  input.onAdmitted?.();
  input.onGenerationPendingChange?.(true);
  try {
    if (input.preparationSignal?.aborted || !isCurrent()) {
      return { admission: "admitted", status: "aborted", reason: "preparation-canceled" };
    }
    input.addMessage(input.userMessage);
    const preparation = input.hasUserMessageSubmittedAutomation
      ? await prepareUserMessage(input, isCurrent)
      : "completed";
    if (preparation === "canceled") {
      return { admission: "admitted", status: "aborted", reason: "preparation-canceled" };
    }
    if (preparation === "failed") {
      return { admission: "admitted", status: "failed", failedStep: "automation-before-stream" };
    }

    const assistantMessageId = createTemporaryMessageId();
    input.addMessage(createAssistantMessage(assistantMessageId, input.userMessage.id ?? null));
    const requestMessages = input.buildRequestMessages(input.messages, input.userMessage, input.chatPromptConfig);
    // Calling the stream is the local handoff: preparation cancel owns work up to this point;
    // the existing generation and Stop lifecycle owns it from the invocation onward.
    input.onGenerationHandoff?.();
    const finalState = await input.executeAssistantStream(
      requestMessages,
      assistantMessageId,
      undefined,
      undefined,
      undefined,
      {
        kind: BEFORE_STREAM_START_REQUEST_SOURCE_KIND.CHAT_INPUT,
        messageId: null,
        mode: null,
      },
      { historyMessages: input.messages, latestMessage: input.userMessage },
    );
    return {
      admission: "admitted",
      ...streamFinalStateToPersistedActionResult({
        actionKind: PERSISTED_ACTION_KIND.SEND_MESSAGE,
        finalState,
        failureStep: PERSISTED_MUTATION_STEP_KIND.ASSISTANT_MESSAGE_PERSIST,
        expectedMessageIdByStep: {
          [PERSISTED_MUTATION_STEP_KIND.USER_MESSAGE_PERSIST]: input.userMessage.id,
          [PERSISTED_MUTATION_STEP_KIND.ASSISTANT_MESSAGE_PERSIST]: assistantMessageId,
        },
      }),
    };
  } catch {
    return {
      admission: "admitted",
      status: "failed",
      failedStep: PERSISTED_MUTATION_STEP_KIND.ASSISTANT_MESSAGE_PERSIST,
    };
  } finally {
    if (isCurrent()) input.onGenerationPendingChange?.(false);
  }
};

/** Typed Decision message builders for chat feature tests. */

import { buildTokenCount } from "@/test/utils/semantic-type-builders";
import type { DecisionInputPart, DecisionOutputPart } from "@/types/api/types.gen";
import type { Message } from "@/types/chat";
import { trustedWireModelId } from "@/types/semantic-types.gen";
import { createTestMessage } from "./builders";

const inputPart = (model: string): DecisionInputPart => ({
  type: "decision_input",
  model: trustedWireModelId(model),
  state: "s",
  questions: {},
});

const outputPart = (model: string): DecisionOutputPart => ({
  type: "decision_output",
  model: trustedWireModelId(model),
  answers: {},
  usage: { input_tokens: buildTokenCount(1), output_tokens: buildTokenCount(0) },
});

export const chatTextMessage = (id: string, parent: string | null): Message =>
  createTestMessage({ id, role: "user", text: "hi", parent_chat_message_id: parent });

export const decisionInputMessage = (id: string, model: string, parent: string | null): Message =>
  createTestMessage({ id, role: "user", parts: [inputPart(model)], parent_chat_message_id: parent });

export const decisionOutputMessage = (id: string, model: string, parent: string | null): Message =>
  createTestMessage({ id, role: "assistant", parts: [outputPart(model)], parent_chat_message_id: parent });

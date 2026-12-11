import { MESSAGE_ROLE } from "@/types/api/contracts.gen";
import type { ModelCapabilities } from "@/types/api/types.gen";
import type { Message } from "@/types/chat";
import { createMessageWithRole } from "@/types/chat";
import { CLIENT_ERROR_CODE, ClientCodedError } from "@/types/errors";

export interface NormalizedTitleRequest {
  requestMessages: Message[];
  historyMessages: Message[];
  latestMessage: Message;
}

const OMITTED_MARKER = "[...omitted...]";
const OMITTED_MARKER_LENGTH = Array.from(OMITTED_MARKER).length;
const MINIMUM_TITLE_CONTEXT_LENGTH = OMITTED_MARKER_LENGTH * 5;

type SelectedMessage = { index: number; message: Message; allocation?: number };

const textLength = (message: Message): number =>
  message.parts.reduce((total, part) => {
    if ((part.type === "text" || part.type === "text_attachment") && typeof part.text === "string") {
      return total + Array.from(part.text).length;
    }
    return total;
  }, 0);

const truncateText = (text: string, length: number): string => {
  const points = Array.from(text);
  if (points.length <= length) return text;
  const remaining = length - OMITTED_MARKER_LENGTH;
  const headLength = Math.ceil(remaining / 2);
  const tailLength = Math.floor(remaining / 2);
  return `${points.slice(0, headLength).join("")}${OMITTED_MARKER}${tailLength ? points.slice(-tailLength).join("") : ""}`;
};

const applyMessageAllocation = (message: Message, allocation: number): Message => {
  let remaining = allocation;
  let textWasCut = false;
  const parts = message.parts.flatMap((part) => {
    if (part.type !== "text" && part.type !== "text_attachment") return [part];
    if (textWasCut) return [];
    if (typeof part.text !== "string") return [part];
    const points = Array.from(part.text);
    if (points.length <= remaining) {
      remaining -= points.length;
      return [part];
    }
    textWasCut = true;
    if (remaining < OMITTED_MARKER_LENGTH * 2) return [];
    const text = truncateText(part.text, remaining);
    remaining = 0;
    return [{ ...part, text }];
  });
  // lint: domain-spread-allow - same-context title selection preserves message metadata
  return { ...message, parts };
};

const chooseWithBudget = (messages: Message[], budget: number): { selected: SelectedMessage[]; omitted: number[] } => {
  const lengths = messages.map(textLength);
  const userIndices = messages.flatMap((message, index) => (message.role === MESSAGE_ROLE.USER ? [index] : []));
  const firstUserIndex = userIndices[0];
  const userLimit = firstUserIndex === undefined ? budget : userIndices.length === 1 ? budget : Math.floor(budget / 2);
  const selected = new Map<number, SelectedMessage>();
  const omitted = new Set<number>();
  let used = 0;
  if (firstUserIndex !== undefined) {
    const length = lengths[firstUserIndex];
    const allocation = Math.min(length, userLimit);
    selected.set(firstUserIndex, { index: firstUserIndex, message: messages[firstUserIndex], allocation });
    used += allocation;
  }

  const addRecent = (indices: number[]) => {
    let stopped = false;
    for (const index of indices.reverse()) {
      if (selected.has(index)) continue;
      const length = lengths[index];
      const remaining = budget - used;
      if (length <= remaining) {
        selected.set(index, { index, message: messages[index] });
        used += length;
        continue;
      }
      if (remaining >= OMITTED_MARKER_LENGTH * 2 && length > 0) {
        selected.set(index, { index, message: messages[index], allocation: remaining });
        used += remaining;
      }
      stopped = true;
      break;
    }
    return stopped;
  };

  const restUsers = userIndices.filter((index) => index !== firstUserIndex);
  addRecent(restUsers);

  const otherRoles = messages.flatMap((message, index) => (message.role !== MESSAGE_ROLE.USER ? [index] : []));
  addRecent(otherRoles);

  for (let index = 0; index < messages.length; index += 1) {
    if (!selected.has(index)) omitted.add(index);
  }
  return { selected: [...selected.values()], omitted: [...omitted] };
};

export const selectTitleContext = (messages: Message[], limit: number): Message[] => {
  if (!Number.isInteger(limit) || limit < MINIMUM_TITLE_CONTEXT_LENGTH) {
    throw new RangeError(
      `Title context character limit must be an integer of at least ${MINIMUM_TITLE_CONTEXT_LENGTH}`,
    );
  }
  const total = messages.reduce((sum, message) => sum + textLength(message), 0);
  if (total <= limit) return messages;

  let result = chooseWithBudget(messages, limit);
  if (result.omitted.length > 0) result = chooseWithBudget(messages, limit - OMITTED_MARKER_LENGTH);

  const selectedByIndex = new Map<number, SelectedMessage>();
  for (const item of result.selected) {
    selectedByIndex.set(item.index, item);
  }
  const firstOmitted = result.omitted[0];
  const output: Message[] = [];
  for (let index = 0; index < messages.length; index += 1) {
    if (index === firstOmitted) output.push(createMessageWithRole(OMITTED_MARKER, MESSAGE_ROLE.USER));
    const selected = selectedByIndex.get(index);
    if (selected)
      output.push(
        selected.allocation === undefined
          ? selected.message
          : applyMessageAllocation(selected.message, selected.allocation),
      );
  }
  return output;
};

const isSupportedTitleMediaPart = (
  part: Message["parts"][number],
  mediaEnabled: boolean,
  capabilities: ModelCapabilities | undefined,
): boolean => {
  if (!mediaEnabled) return false;
  if (part.type === "image") {
    return (
      capabilities?.image_input === "supported" &&
      typeof part.media_asset_id === "string" &&
      typeof part.media_type === "string"
    );
  }
  if (part.type === "input_audio") {
    return (
      capabilities?.audio_input === "supported" &&
      typeof part.media_asset_id === "string" &&
      typeof part.media_type === "string" &&
      typeof part.format === "string"
    );
  }
  return false;
};

export const filterTitleRequestMessages = (
  messages: Message[],
  mediaEnabled: boolean,
  capabilities: ModelCapabilities | undefined,
): Message[] =>
  messages.flatMap((message) => {
    const parts = message.parts
      .filter((part) => {
        if (part.type === "image" || part.type === "input_audio") {
          return isSupportedTitleMediaPart(part, mediaEnabled, capabilities);
        }
        return part.type === "text" || part.type === "text_attachment";
      })
      .map((part) => {
        if (part.type !== "text" || typeof part.text !== "string") return part;
        return { ...part, text: part.text.trim() };
      });
    const hasMeaningfulText = parts.some(
      (part) => part.type === "text" && typeof part.text === "string" && part.text.trim().length > 0,
    );
    const hasSupportedMedia = parts.some((part) => part.type === "image" || part.type === "input_audio");
    if (!hasMeaningfulText && !hasSupportedMedia) return [];

    // lint: domain-spread-allow - same-context title filtering preserves message metadata
    return [{ ...message, parts }];
  });

export const normalizeTitleRequest = (
  messages: Message[],
  prompt: string,
  defaultPrompt: string,
  mediaEnabled: boolean,
  capabilities: ModelCapabilities | undefined,
  contextMaxChars: number,
): NormalizedTitleRequest => {
  if (!messages || messages.length === 0) {
    throw new ClientCodedError(CLIENT_ERROR_CODE.TITLE_GENERATION_MESSAGES_REQUIRED, undefined, { messageCount: 0 });
  }

  const historyMessages = selectTitleContext(
    filterTitleRequestMessages(messages, mediaEnabled, capabilities),
    contextMaxChars,
  );

  if (historyMessages.length === 0) {
    throw new ClientCodedError(CLIENT_ERROR_CODE.TITLE_GENERATION_MESSAGES_REQUIRED, undefined, {
      messageCount: messages.length,
      filteredMessageCount: 0,
    });
  }

  const promptMessage = createMessageWithRole(prompt.trim() || defaultPrompt, MESSAGE_ROLE.USER);
  return {
    requestMessages: [...historyMessages, promptMessage],
    historyMessages,
    latestMessage: promptMessage,
  };
};

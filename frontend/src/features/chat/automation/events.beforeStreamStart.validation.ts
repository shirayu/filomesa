import {
  BEFORE_STREAM_START_REQUEST_SOURCE_KIND,
  BEFORE_STREAM_START_REQUEST_SOURCE_MODE,
} from "@/types/workflow/contracts.gen";
import type { BeforeStreamStartEventInput } from "./events";

export const assertBeforeStreamStartModelAllowed = (input: BeforeStreamStartEventInput): void => {
  const allowsMissingModel =
    input.requestSource.kind === BEFORE_STREAM_START_REQUEST_SOURCE_KIND.CONVERSATION_TITLE_GENERATE &&
    input.requestSource.mode === BEFORE_STREAM_START_REQUEST_SOURCE_MODE.AUTO;
  if (input.selectedModel === null && !allowsMissingModel) {
    throw new Error("chat automation event requires selectedModel");
  }
};

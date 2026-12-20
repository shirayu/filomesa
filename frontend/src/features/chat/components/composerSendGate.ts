interface ComposerSendGateInput {
  inputValue: string;
  attachmentCount: number;
  isUploading: boolean;
  hasFailedImages: boolean;
  hasFailedAudios: boolean;
  exceedsLimit: boolean;
  isModalActive: boolean;
  mutationUnavailable: boolean;
  /** The structured output input cannot be turned into a valid response_format; never fall back to plain generation. */
  structuredOutputInvalid: boolean;
}

/** Whether the composer may submit: it needs content, and neither unsettled attachments nor the surrounding context may block it. */
export const isComposerSendable = (input: ComposerSendGateInput): boolean =>
  (input.inputValue.trim() !== "" || input.attachmentCount > 0) &&
  !input.isUploading &&
  !input.hasFailedImages &&
  !input.hasFailedAudios &&
  !input.exceedsLimit &&
  !input.isModalActive &&
  !input.mutationUnavailable &&
  !input.structuredOutputInvalid;

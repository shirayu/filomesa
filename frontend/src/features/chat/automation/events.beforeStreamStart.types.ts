import type { ChatPromptConfig } from "@/types/api/types.gen";
import type { ChatParams, Message } from "@/types/chat";
import type { MessageId, WireModelId } from "@/types/semantic-types.gen";
import type {
  BeforeStreamStartRequestSourceKind,
  BeforeStreamStartRequestSourceMode,
} from "@/types/workflow/contracts.gen";

export interface BeforeStreamStartEventInput {
  selectedModel: WireModelId | null;
  conversationModel: WireModelId;
  chatParams: ChatParams;
  chatPromptConfig?: ChatPromptConfig | null;
  requestMessages: Message[];
  assistantMessageId: MessageId;
  regeneratingSourceMessageId?: MessageId | null;
  initialContent?: string;
  continuationSourceMessageId?: MessageId | null;
  requestSource: BeforeStreamStartRequestSource;
}

export interface BeforeStreamStartRequestSource {
  kind: BeforeStreamStartRequestSourceKind;
  messageId?: MessageId | null;
  mode?: BeforeStreamStartRequestSourceMode | null;
}

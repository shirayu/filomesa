import { forwardRef, type Ref } from "react";
import {
  type ChatComposerHandle,
  type ChatComposerProps,
  ChatComposer as RuntimeChatComposer,
} from "@/features/chat/components/ChatComposer";
import type { ContextUsageDisplay } from "@/features/chat/components/contextUsage";
import type { ImportedChatPortableDocument } from "@/features/chat/import-export/chatImportParser";
import { CHAT_BOUNDARY_KEYS } from "@/features/chat/shared/chatBoundaryKey";
import type { ChatAuthoringMode } from "@/features/chat/shared/roles";
import type { ChatExportFormat } from "@/types/api/types.gen";
import type { Message, RenderableAttachmentPart } from "@/types/chat";
import type { ChatBoundaryKey, UserId } from "@/types/semantic-types.gen";

export type { ChatComposerHandle };

const DEFAULT_TEST_CONTEXT_USAGE: ContextUsageDisplay = { status: "unknown", reasonKey: "windowUnknown" };

export type TestChatComposerProps = {
  userId?: UserId | null;
  chatBoundaryKey?: ChatBoundaryKey;
  messages: Message[];
  contextUsage?: ContextUsageDisplay;
  selectedRole: ChatAuthoringMode;
  isLoading: boolean;
  isTempMode?: boolean;
  imageAttachDisabled?: boolean;
  audioAttachDisabled?: boolean;
  onSendMessage: (
    message: string,
    attachmentParts: RenderableAttachmentPart[] | undefined,
    onAdmitted: () => void,
  ) => void;
  onStopMessage: () => void;
  onExport: () => void;
  onImport?: (file: File) => Promise<void>;
  onImportData?: (data: ImportedChatPortableDocument) => Promise<void>;
  onFormatChange: (format: ChatExportFormat) => void;
  onRoleChange: (role: ChatAuthoringMode) => void;
  exportFormat: ChatExportFormat;
  className?: string;
  textareaRef?: Ref<HTMLTextAreaElement>;
};

export const toChatComposerProps = ({
  messages,
  contextUsage = DEFAULT_TEST_CONTEXT_USAGE,
  selectedRole,
  isLoading,
  isTempMode,
  imageAttachDisabled,
  audioAttachDisabled,
  onSendMessage,
  onStopMessage,
  onImport,
  onImportData,
  onRoleChange,
  className,
  textareaRef,
  userId,
  chatBoundaryKey,
}: TestChatComposerProps): ChatComposerProps => ({
  identity: {
    userId: userId ?? null,
    chatBoundaryKey: chatBoundaryKey ?? CHAT_BOUNDARY_KEYS.new,
  },
  conversation: { messages, contextUsage },
  authoring: {
    selectedRole,
    isLoading,
    isTempMode,
    imageAttachDisabled,
    audioAttachDisabled,
    onRoleChange,
  },
  commands: {
    onSendMessage,
    onStopMessage,
  },
  transfer: {
    onImport,
    onImportData,
  },
  view: {
    className,
    textareaRef,
  },
});

export const TestChatComposer = forwardRef<ChatComposerHandle, TestChatComposerProps>((props, ref) => (
  <RuntimeChatComposer ref={ref} {...toChatComposerProps(props)} />
));

TestChatComposer.displayName = "TestChatComposer";

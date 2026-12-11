import { memo } from "react";
import { ChatHeader, type ChatHeaderProps } from "@/features/chat/components/layout/ChatHeader";

export type ChatHeaderSectionProps = ChatHeaderProps;

export const ChatHeaderSection = memo((props: ChatHeaderSectionProps) => {
  return <ChatHeader {...props} />;
});

ChatHeaderSection.displayName = "ChatHeaderSection";

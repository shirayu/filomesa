import { Bot, Terminal, User, UserX } from "lucide-react";
import { MESSAGE_ROLE, type MessageRole } from "@/types/api/contracts.gen";

export type ChatAuthoringMode = MessageRole | "user_no_generation";

interface ChatRoleOption {
  role: MessageRole;
  shouldGenerateResponse: boolean;
  labelKey: string;
}

interface ChatRoleStyle {
  iconComponent: React.ComponentType<{ className?: string }>;
  trigger: string;
  item: string;
  icon: string;
  message: string;
  navigationHover: string;
  messageMargin: string;
  header: string;
  sendButton: string;
  editBorder: string;
}

export const CHAT_ROLE_OPTIONS: Record<ChatAuthoringMode, ChatRoleOption> = {
  [MESSAGE_ROLE.USER]: { role: MESSAGE_ROLE.USER, shouldGenerateResponse: true, labelKey: "chat.roles.user" },
  user_no_generation: {
    role: MESSAGE_ROLE.USER,
    shouldGenerateResponse: false,
    labelKey: "chat.roles.userNoGeneration",
  },
  [MESSAGE_ROLE.ASSISTANT]: {
    role: MESSAGE_ROLE.ASSISTANT,
    shouldGenerateResponse: false,
    labelKey: "chat.roles.assistant",
  },
  [MESSAGE_ROLE.SYSTEM]: { role: MESSAGE_ROLE.SYSTEM, shouldGenerateResponse: false, labelKey: "chat.roles.system" },
};

export const CHAT_ROLE_ORDER: ChatAuthoringMode[] = [
  MESSAGE_ROLE.USER,
  "user_no_generation",
  MESSAGE_ROLE.ASSISTANT,
  MESSAGE_ROLE.SYSTEM,
];

const CHAT_ROLE_STYLES: Record<ChatAuthoringMode, ChatRoleStyle> = {
  user: {
    iconComponent: User,
    trigger:
      "bg-muted/50 text-muted-foreground hover:bg-accent hover:text-accent-foreground dark:bg-muted/30 dark:hover:bg-accent/50",
    item: "bg-sky-100 text-sky-900 data-[highlighted]:bg-sky-200 data-[highlighted]:text-sky-950 focus:bg-sky-200 focus:text-sky-950 dark:bg-sky-950/40 dark:text-sky-100 dark:data-[highlighted]:bg-sky-900/60 dark:data-[highlighted]:text-sky-50 dark:focus:bg-sky-900/60 dark:focus:text-sky-50",
    icon: "text-sky-800 dark:text-sky-200",
    message: "bg-sky-100/80 text-sky-950 dark:bg-sky-950/35 dark:text-sky-50",
    navigationHover:
      "hover:border-sky-400 hover:bg-sky-100/80 hover:text-sky-950 dark:hover:border-sky-600 dark:hover:bg-sky-950/35 dark:hover:text-sky-50",
    messageMargin: "md:ml-12",
    header: "bg-sky-100 text-sky-950 dark:bg-sky-950 dark:text-sky-50",
    sendButton: "bg-sky-600 text-white hover:bg-sky-700 dark:bg-sky-500 dark:hover:bg-sky-400",
    editBorder: "border-sky-400 dark:border-sky-600",
  },
  user_no_generation: {
    iconComponent: UserX,
    trigger:
      "bg-muted/50 text-muted-foreground hover:bg-accent hover:text-accent-foreground dark:bg-muted/30 dark:hover:bg-accent/50",
    item: "bg-sky-100 text-sky-900 data-[highlighted]:bg-sky-200 data-[highlighted]:text-sky-950 focus:bg-sky-200 focus:text-sky-950 dark:bg-sky-950/40 dark:text-sky-100 dark:data-[highlighted]:bg-sky-900/60 dark:data-[highlighted]:text-sky-50 dark:focus:bg-sky-900/60 dark:focus:text-sky-50",
    icon: "text-sky-800 dark:text-sky-200",
    message: "bg-sky-100/80 text-sky-950 dark:bg-sky-950/35 dark:text-sky-50",
    navigationHover:
      "hover:border-sky-400 hover:bg-sky-100/80 hover:text-sky-950 dark:hover:border-sky-600 dark:hover:bg-sky-950/35 dark:hover:text-sky-50",
    messageMargin: "md:ml-12",
    header: "bg-sky-100 text-sky-950 dark:bg-sky-950 dark:text-sky-50",
    sendButton: "bg-sky-600 text-white hover:bg-sky-700 dark:bg-sky-500 dark:hover:bg-sky-400",
    editBorder: "border-sky-400 dark:border-sky-600",
  },
  assistant: {
    iconComponent: Bot,
    trigger:
      "bg-muted/50 text-muted-foreground hover:bg-accent hover:text-accent-foreground dark:bg-muted/30 dark:hover:bg-accent/50",
    item: "bg-amber-100 text-amber-950 data-[highlighted]:bg-amber-200 data-[highlighted]:text-amber-950 focus:bg-amber-200 focus:text-amber-950 dark:bg-amber-950/40 dark:text-amber-100 dark:data-[highlighted]:bg-amber-900/60 dark:data-[highlighted]:text-amber-50 dark:focus:bg-amber-900/60 dark:focus:text-amber-50",
    icon: "text-amber-800 dark:text-amber-200",
    message: "bg-amber-100/80 text-amber-950 dark:bg-amber-950/35 dark:text-amber-50",
    navigationHover:
      "hover:border-amber-400 hover:bg-amber-100/80 hover:text-amber-950 dark:hover:border-amber-600 dark:hover:bg-amber-950/35 dark:hover:text-amber-50",
    messageMargin: "md:mr-12",
    header: "bg-amber-100 text-amber-950 dark:bg-amber-950 dark:text-amber-50",
    sendButton: "bg-amber-600 text-white hover:bg-amber-700 dark:bg-amber-500 dark:hover:bg-amber-400",
    editBorder: "border-amber-400 dark:border-amber-600",
  },
  system: {
    iconComponent: Terminal,
    trigger:
      "bg-muted/50 text-muted-foreground hover:bg-accent hover:text-accent-foreground dark:bg-muted/30 dark:hover:bg-accent/50",
    item: "bg-teal-100 text-teal-950 data-[highlighted]:bg-teal-200 data-[highlighted]:text-teal-950 focus:bg-teal-200 focus:text-teal-950 dark:bg-teal-950/40 dark:text-teal-100 dark:data-[highlighted]:bg-teal-900/60 dark:data-[highlighted]:text-teal-50 dark:focus:bg-teal-900/60 dark:focus:text-teal-50",
    icon: "text-teal-800 dark:text-teal-200",
    message: "bg-teal-100/80 text-teal-950 dark:bg-teal-950/35 dark:text-teal-50",
    navigationHover:
      "hover:border-teal-400 hover:bg-teal-100/80 hover:text-teal-950 dark:hover:border-teal-600 dark:hover:bg-teal-950/35 dark:hover:text-teal-50",
    messageMargin: "md:mx-6",
    header: "bg-teal-100 text-teal-950 dark:bg-teal-950 dark:text-teal-50",
    sendButton: "bg-teal-600 text-white hover:bg-teal-700 dark:bg-teal-500 dark:hover:bg-teal-400",
    editBorder: "border-teal-400 dark:border-teal-600",
  },
};

export const getChatRoleStyle = (role: ChatAuthoringMode): ChatRoleStyle => CHAT_ROLE_STYLES[role];

export type ChatShortcutAction =
  | "focusInput"
  | "stopMessage"
  | "toggleSendRole"
  | "scrollToLatest"
  | "toggleModelSelect"
  | "jumpToPreviousMessage"
  | "jumpToNextMessage"
  | "openMessageNavigation"
  | "openMessageSearch";

type ChatShortcutCondition = "idle" | "loading" | undefined;

export type ChatShortcutCategory = "composing" | "navigation" | "general";

export interface ChatShortcutVariant {
  keys: string[];
  action?: ChatShortcutAction;
  condition?: ChatShortcutCondition;
  key?: string;
  ctrlKey?: boolean;
  altKey?: boolean;
  shiftKey?: boolean;
  metaKey?: boolean;
  allowInEditable?: boolean;
}

export interface ChatShortcutDefinition {
  descriptionKey: string;
  category: ChatShortcutCategory;
  variants: ChatShortcutVariant[];
}

export const CHAT_SHORTCUT_DEFINITIONS: ChatShortcutDefinition[] = [
  {
    descriptionKey: "chat.shortcuts.focusInput",
    category: "composing",
    variants: [
      {
        keys: ["F2"],
        key: "F2",
        action: "focusInput",
        condition: "idle",
      },
      {
        keys: ["Ctrl", "I"],
        key: "i",
        ctrlKey: true,
        action: "focusInput",
        condition: "idle",
      },
    ],
  },
  {
    descriptionKey: "chat.shortcuts.scrollToLatest",
    category: "navigation",
    variants: [
      {
        keys: ["Ctrl", "Shift", "ArrowDown"],
        key: "ArrowDown",
        ctrlKey: true,
        shiftKey: true,
        allowInEditable: true,
        action: "scrollToLatest",
      },
      {
        keys: ["Cmd", "Shift", "ArrowDown"],
        key: "ArrowDown",
        metaKey: true,
        shiftKey: true,
        allowInEditable: true,
        action: "scrollToLatest",
      },
    ],
  },
  {
    descriptionKey: "chat.shortcuts.jumpToPreviousMessage",
    category: "navigation",
    variants: [
      {
        keys: ["Ctrl", "ArrowUp"],
        key: "ArrowUp",
        ctrlKey: true,
        allowInEditable: true,
        action: "jumpToPreviousMessage",
      },
      {
        keys: ["Cmd", "ArrowUp"],
        key: "ArrowUp",
        metaKey: true,
        allowInEditable: true,
        action: "jumpToPreviousMessage",
      },
    ],
  },
  {
    descriptionKey: "chat.shortcuts.jumpToNextMessage",
    category: "navigation",
    variants: [
      {
        keys: ["Ctrl", "ArrowDown"],
        key: "ArrowDown",
        ctrlKey: true,
        allowInEditable: true,
        action: "jumpToNextMessage",
      },
      {
        keys: ["Cmd", "ArrowDown"],
        key: "ArrowDown",
        metaKey: true,
        allowInEditable: true,
        action: "jumpToNextMessage",
      },
    ],
  },
  {
    descriptionKey: "chat.shortcuts.stopStreaming",
    category: "general",
    variants: [
      {
        keys: ["Escape"],
        key: "Escape",
        allowInEditable: true,
        action: "stopMessage",
        condition: "loading",
      },
    ],
  },
  {
    descriptionKey: "chat.shortcuts.toggleSendRole",
    category: "composing",
    variants: [
      {
        keys: ["Ctrl", "Alt", "S"],
        key: "s",
        ctrlKey: true,
        altKey: true,
        action: "toggleSendRole",
        allowInEditable: true,
      },
      {
        keys: ["Ctrl", "."],
        key: ".",
        ctrlKey: true,
        action: "toggleSendRole",
        allowInEditable: true,
      },
      {
        keys: ["Cmd", "."],
        key: ".",
        metaKey: true,
        action: "toggleSendRole",
        allowInEditable: true,
      },
    ],
  },
  {
    descriptionKey: "chat.shortcuts.toggleModelSelect",
    category: "general",
    variants: [
      {
        keys: ["F4"],
        key: "F4",
        action: "toggleModelSelect",
        allowInEditable: true,
      },
    ],
  },
  {
    descriptionKey: "chat.shortcuts.openMessageNavigation",
    category: "navigation",
    variants: [
      {
        keys: ["F8"],
        key: "F8",
        allowInEditable: true,
        action: "openMessageNavigation",
      },
    ],
  },
  {
    descriptionKey: "chat.shortcuts.openMessageSearch",
    category: "navigation",
    variants: [
      {
        keys: ["Ctrl", "F"],
        key: "f",
        ctrlKey: true,
        allowInEditable: true,
        action: "openMessageSearch",
      },
      {
        keys: ["Cmd", "F"],
        key: "f",
        metaKey: true,
        allowInEditable: true,
        action: "openMessageSearch",
      },
    ],
  },
];

export const GLOBAL_SEARCH_SHORTCUT: ChatShortcutDefinition = {
  descriptionKey: "chat.shortcuts.searchMessages",
  category: "navigation",
  variants: [
    {
      keys: ["Ctrl", "Shift", "F"],
      key: "F",
      ctrlKey: true,
      shiftKey: true,
      allowInEditable: true,
    },
    {
      keys: ["Cmd", "Shift", "F"],
      key: "F",
      metaKey: true,
      shiftKey: true,
      allowInEditable: true,
    },
  ],
};

export const CHAT_SHORTCUT_DISPLAY_ONLY: ChatShortcutDefinition[] = [
  {
    descriptionKey: "chat.shortcuts.sendMessage",
    category: "composing",
    variants: [
      {
        keys: ["Enter"],
      },
    ],
  },
  {
    descriptionKey: "chat.shortcuts.saveEditedMessage",
    category: "composing",
    variants: [
      {
        keys: ["Ctrl", "Enter"],
      },
      {
        keys: ["Cmd", "Enter"],
      },
    ],
  },
  {
    descriptionKey: "chat.shortcuts.newLine",
    category: "composing",
    variants: [
      {
        keys: ["Shift", "Enter"],
      },
    ],
  },
];

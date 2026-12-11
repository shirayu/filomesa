export interface KeyboardShortcutConfig {
  key: string;
  ctrlKey?: boolean;
  altKey?: boolean;
  shiftKey?: boolean;
  metaKey?: boolean;
  action: () => void;
  condition?: () => boolean;
  preventDefault?: boolean;
  allowInEditable?: boolean;
  description?: string;
}

export interface ChatKeyboardShortcuts {
  focusInput: () => void;
  stopMessage: () => void;
  toggleSendRole: () => void;
  scrollToLatest: () => void;
  toggleModelSelect: () => void;
  jumpToPreviousMessage: () => void;
  jumpToNextMessage: () => void;
  openMessageNavigation: () => void;
  openMessageSearch: () => void;
}

export interface KeyboardShortcutHookOptions {
  shortcuts: KeyboardShortcutConfig[];
  enabled?: boolean;
}

import type { ReactNode } from "react";
import { vi } from "vitest";

vi.mock("react-i18next", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-i18next")>()),
  useTranslation: () => ({
    t: (key: string) => key,
  }),
}));

vi.mock("@/components/ui/dropdown-menu", () => ({
  DropdownMenu: ({ children }: { children: ReactNode }) => <>{children}</>,
  DropdownMenuTrigger: ({ children }: { children: ReactNode }) => <>{children}</>,
  DropdownMenuContent: ({ children }: { children: ReactNode }) => <>{children}</>,
  DropdownMenuItem: ({
    children,
    onSelect,
    disabled = false,
  }: {
    children: ReactNode;
    onSelect?: (event: { preventDefault: () => void }) => void;
    disabled?: boolean;
  }) => (
    <button
      type="button"
      disabled={disabled}
      onClick={() => {
        if (disabled) {
          return;
        }
        onSelect?.({
          preventDefault: () => undefined,
        });
      }}
    >
      {children}
    </button>
  ),
}));

vi.mock("@/features/chat/components/DeleteMessageDialog", () => ({
  DeleteMessageDialog: ({
    open,
    onOpenChange,
    onConfirm,
    isDeleting,
  }: {
    open: boolean;
    onOpenChange: (open: boolean) => void;
    onConfirm: () => void;
    isDeleting?: boolean;
  }) =>
    open ? (
      <div data-testid="delete-dialog">
        <button type="button" onClick={() => onOpenChange(false)} disabled={isDeleting}>
          chat.delete.cancel
        </button>
        <button type="button" onClick={onConfirm} disabled={isDeleting}>
          {isDeleting ? "common.states.deleting" : "chat.delete.confirm"}
        </button>
      </div>
    ) : null,
}));

export const mockReactI18next = () => undefined;

export const mockDropdownMenu = () => undefined;

export const mockDeleteDialog = () => undefined;

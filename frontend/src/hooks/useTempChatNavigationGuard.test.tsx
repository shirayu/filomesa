import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ReactNode } from "react";
import { describe, expect, it, vi } from "vitest";
import type { TempChatSaveResult } from "@/hooks/useTempChatSaveAction";
import { parseSessionId } from "@/types/semantic-types.gen";
import { ComposerDirtyProvider, useComposerDirty } from "./useComposerDirty";
import { TempChatNavigationGuardProvider, useTempChatNavigationGuard } from "./useTempChatNavigationGuard";
import { TempChatResetProvider, useTempChatReset } from "./useTempChatReset";
import { TempChatSaveActionProvider, useTempChatSaveAction } from "./useTempChatSaveAction";

vi.mock("react-i18next", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-i18next")>()),
  useTranslation: () => ({ t: (key: string) => key }),
}));

const AllProviders = ({ children }: { children: ReactNode }) => (
  <ComposerDirtyProvider>
    <TempChatSaveActionProvider>
      <TempChatResetProvider>
        <TempChatNavigationGuardProvider>{children}</TempChatNavigationGuardProvider>
      </TempChatResetProvider>
    </TempChatSaveActionProvider>
  </ComposerDirtyProvider>
);
const SAVED_SESSION_ID = parseSessionId("00000000-0000-4000-8000-000000000202");

// Triggers confirmNavigation with a given action callback
const GuardTrigger = ({ onNavigate }: { onNavigate: () => void }) => {
  const { confirmNavigation } = useTempChatNavigationGuard();
  return (
    <button type="button" onClick={() => confirmNavigation(onNavigate)}>
      navigate
    </button>
  );
};

// Sets dirty.hasText=true in the Context
const SetDirtyText = () => {
  const { setDirty } = useComposerDirty();
  return (
    <button type="button" onClick={() => setDirty({ hasText: true, hasImages: false })}>
      set dirty text
    </button>
  );
};

// Sets saveAction.isVisible=true in the Context
const SetSaveActionVisible = ({
  onSave = async () => ({ status: "failed" as const }),
  disabled = false,
  saving = false,
}: {
  onSave?: () => Promise<TempChatSaveResult>;
  disabled?: boolean;
  saving?: boolean;
}) => {
  const { setSaveAction } = useTempChatSaveAction();
  return (
    <button
      type="button"
      onClick={() => setSaveAction({ isVisible: true, isDisabled: disabled, isSaving: saving, onSave })}
    >
      set save visible
    </button>
  );
};

// Registers a spy as the draft discard handler
const SpyOnDiscardDraft = ({ spy }: { spy: () => void }) => {
  const { registerDraftDiscardHandler } = useComposerDirty();
  registerDraftDiscardHandler(spy);
  return null;
};

// Registers a spy as the TempChat reset handler
const SpyOnTriggerReset = ({ spy }: { spy: () => void }) => {
  const { registerResetHandler } = useTempChatReset();
  registerResetHandler(spy);
  return null;
};

describe("useTempChatNavigationGuard", () => {
  describe("when nothing is dirty (saveAction.isVisible=false, dirty=clean)", () => {
    it("calls action immediately without showing a dialog", async () => {
      const user = userEvent.setup();
      const action = vi.fn();

      render(
        <AllProviders>
          <GuardTrigger onNavigate={action} />
        </AllProviders>,
      );

      await user.click(screen.getByRole("button", { name: "navigate" }));

      expect(action).toHaveBeenCalledTimes(1);
      expect(screen.queryByRole("alertdialog")).not.toBeInTheDocument();
    });
  });

  describe("when dirty.hasText=true, saveAction.isVisible=false (normal chat with unsent text)", () => {
    it("shows discard draft dialog", async () => {
      const user = userEvent.setup();
      const action = vi.fn();

      render(
        <AllProviders>
          <SetDirtyText />
          <GuardTrigger onNavigate={action} />
        </AllProviders>,
      );

      await user.click(screen.getByRole("button", { name: "set dirty text" }));
      await user.click(screen.getByRole("button", { name: "navigate" }));

      expect(screen.getByRole("alertdialog")).toBeInTheDocument();
      expect(screen.getByText("chat.actions.discardDraftConfirmTitle")).toBeInTheDocument();
      expect(screen.getByText("chat.actions.discardDraftConfirmMessage")).toBeInTheDocument();
      expect(action).not.toHaveBeenCalled();
    });

    it("calls discardDraft (NOT triggerReset) on confirm", async () => {
      const user = userEvent.setup();
      const action = vi.fn();
      const discardSpy = vi.fn();
      const resetSpy = vi.fn();

      render(
        <AllProviders>
          <SetDirtyText />
          <SpyOnDiscardDraft spy={discardSpy} />
          <SpyOnTriggerReset spy={resetSpy} />
          <GuardTrigger onNavigate={action} />
        </AllProviders>,
      );

      await user.click(screen.getByRole("button", { name: "set dirty text" }));
      await user.click(screen.getByRole("button", { name: "navigate" }));
      await user.click(screen.getByText("chat.actions.discardDraftConfirm"));

      expect(discardSpy).toHaveBeenCalledTimes(1);
      expect(resetSpy).not.toHaveBeenCalled();
      expect(action).toHaveBeenCalledTimes(1);
    });

    it("does NOT call action when user cancels", async () => {
      const user = userEvent.setup();
      const action = vi.fn();

      render(
        <AllProviders>
          <SetDirtyText />
          <GuardTrigger onNavigate={action} />
        </AllProviders>,
      );

      await user.click(screen.getByRole("button", { name: "set dirty text" }));
      await user.click(screen.getByRole("button", { name: "navigate" }));
      await user.click(screen.getByText("common.actions.cancel"));

      expect(action).not.toHaveBeenCalled();
    });
  });

  describe("when saveAction.isVisible=true, dirty=clean (TempChat with messages)", () => {
    it("shows reset TempChat dialog", async () => {
      const user = userEvent.setup();
      const action = vi.fn();

      render(
        <AllProviders>
          <SetSaveActionVisible />
          <GuardTrigger onNavigate={action} />
        </AllProviders>,
      );

      await user.click(screen.getByRole("button", { name: "set save visible" }));
      await user.click(screen.getByRole("button", { name: "navigate" }));

      expect(screen.getByRole("button", { name: "chat.actions.resetTempChatConfirm" })).toHaveClass("bg-destructive");
      expect(screen.getByRole("alertdialog")).toBeInTheDocument();
      expect(screen.getByText("chat.actions.resetTempChatConfirmTitle")).toBeInTheDocument();
      expect(screen.getByText("chat.actions.resetTempChatConfirmMessage")).toBeInTheDocument();
    });

    it("calls triggerReset (NOT discardDraft) on confirm", async () => {
      const user = userEvent.setup();
      const action = vi.fn();
      const discardSpy = vi.fn();
      const resetSpy = vi.fn();

      render(
        <AllProviders>
          <SetSaveActionVisible />
          <SpyOnDiscardDraft spy={discardSpy} />
          <SpyOnTriggerReset spy={resetSpy} />
          <GuardTrigger onNavigate={action} />
        </AllProviders>,
      );

      await user.click(screen.getByRole("button", { name: "set save visible" }));
      await user.click(screen.getByRole("button", { name: "navigate" }));
      await user.click(screen.getByText("chat.actions.resetTempChatConfirm"));

      expect(resetSpy).toHaveBeenCalledTimes(1);
      expect(discardSpy).not.toHaveBeenCalled();
      expect(action).toHaveBeenCalledTimes(1);
    });

    it("saves without resetting or running the pending navigation", async () => {
      const user = userEvent.setup();
      const navigate = vi.fn();
      const reset = vi.fn();
      const onSave = vi.fn(async () => ({ status: "saved" as const, sessionId: SAVED_SESSION_ID }));

      render(
        <AllProviders>
          <SetSaveActionVisible onSave={onSave} />
          <SpyOnTriggerReset spy={reset} />
          <GuardTrigger onNavigate={navigate} />
        </AllProviders>,
      );

      await user.click(screen.getByRole("button", { name: "set save visible" }));
      await user.click(screen.getByRole("button", { name: "navigate" }));
      expect(screen.getByRole("button", { name: "chat.actions.saveToChat" })).toHaveClass("border");
      await user.click(screen.getByRole("button", { name: "chat.actions.saveToChat" }));

      expect(onSave).toHaveBeenCalledOnce();
      expect(reset).not.toHaveBeenCalled();
      expect(navigate).not.toHaveBeenCalled();
      expect(screen.queryByRole("alertdialog")).not.toBeInTheDocument();
    });

    it("keeps the dialog open when saving fails", async () => {
      const user = userEvent.setup();
      const onSave = vi.fn(async () => ({ status: "failed" as const }));

      render(
        <AllProviders>
          <SetSaveActionVisible onSave={onSave} />
          <GuardTrigger onNavigate={vi.fn()} />
        </AllProviders>,
      );

      await user.click(screen.getByRole("button", { name: "set save visible" }));
      await user.click(screen.getByRole("button", { name: "navigate" }));
      await user.click(screen.getByRole("button", { name: "chat.actions.saveToChat" }));

      expect(onSave).toHaveBeenCalledOnce();
      expect(screen.getByRole("alertdialog")).toBeInTheDocument();
    });

    it("disables every action while saving", async () => {
      const user = userEvent.setup();
      render(
        <AllProviders>
          <SetSaveActionVisible disabled saving />
          <GuardTrigger onNavigate={vi.fn()} />
        </AllProviders>,
      );

      await user.click(screen.getByRole("button", { name: "set save visible" }));
      await user.click(screen.getByRole("button", { name: "navigate" }));

      expect(screen.getByRole("button", { name: "common.actions.cancel" })).toBeDisabled();
      expect(screen.getByRole("button", { name: "chat.actions.savingTempChat" })).toBeDisabled();
      expect(screen.getByRole("button", { name: "chat.actions.resetTempChatConfirm" })).toBeDisabled();
    });
  });

  describe("when saveAction.isVisible=true AND dirty.hasText=true (TempChat + unsent text)", () => {
    it("shows combined reset dialog with draft-inclusive message", async () => {
      const user = userEvent.setup();

      render(
        <AllProviders>
          <SetSaveActionVisible />
          <SetDirtyText />
          <GuardTrigger onNavigate={vi.fn()} />
        </AllProviders>,
      );

      await user.click(screen.getByRole("button", { name: "set save visible" }));
      await user.click(screen.getByRole("button", { name: "set dirty text" }));
      await user.click(screen.getByRole("button", { name: "navigate" }));

      expect(screen.getByText("chat.actions.resetTempChatConfirmTitle")).toBeInTheDocument();
      expect(screen.getByText("chat.actions.resetTempChatWithDraftConfirmMessage")).toBeInTheDocument();
    });
  });

  it("throws when used outside provider", () => {
    const consoleSpy = vi.spyOn(console, "error").mockImplementation(() => {});
    expect(() => {
      render(<GuardTrigger onNavigate={vi.fn()} />);
    }).toThrow("useTempChatNavigationGuard must be used within TempChatNavigationGuardProvider");
    consoleSpy.mockRestore();
  });
});

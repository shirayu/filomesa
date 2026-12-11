import { render, screen } from "@testing-library/react";
import { StrictMode } from "react";
import { renderToString } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { AlertDialog, AlertDialogContent } from "@/components/ui/alert-dialog";
import { Dialog, DialogContent } from "@/components/ui/dialog";
import { ModalActivityProvider, useModalActivity, useRegisterModalActivity } from "@/components/ui/modal-activity";
import { Sheet, SheetContent } from "@/components/ui/sheet";

const ActivityProbe = () => {
  const { activeCount } = useModalActivity();
  return <output aria-label="modal count">{activeCount}</output>;
};

const Registration = () => {
  useRegisterModalActivity();
  return null;
};

describe("ModalActivityProvider", () => {
  it("tracks nested registrations independently", () => {
    const { rerender } = render(
      <ModalActivityProvider>
        <ActivityProbe />
        <Registration />
        <Registration />
      </ModalActivityProvider>,
    );
    expect(screen.getByLabelText("modal count")).toHaveTextContent("2");

    rerender(
      <ModalActivityProvider>
        <ActivityProbe />
        <Registration />
      </ModalActivityProvider>,
    );
    expect(screen.getByLabelText("modal count")).toHaveTextContent("1");
  });

  it("does not leak registrations under StrictMode", () => {
    const { unmount } = render(
      <StrictMode>
        <ModalActivityProvider>
          <ActivityProbe />
          <Registration />
        </ModalActivityProvider>
      </StrictMode>,
    );
    expect(screen.getByLabelText("modal count")).toHaveTextContent("1");
    unmount();
  });

  it.each([
    ["Dialog", <DialogContent key="dialog">dialog</DialogContent>, Dialog],
    ["AlertDialog", <AlertDialogContent key="alert">alert</AlertDialogContent>, AlertDialog],
    ["Sheet", <SheetContent key="sheet">sheet</SheetContent>, Sheet],
  ])("registers mounted %s content", (_name, content, Root) => {
    render(
      <ModalActivityProvider>
        <ActivityProbe />
        <Root open>{content}</Root>
      </ModalActivityProvider>,
    );
    expect(screen.getByLabelText("modal count")).toHaveTextContent("1");
  });

  it("does not register closed content that has no mounted modal DOM", () => {
    render(
      <ModalActivityProvider>
        <ActivityProbe />
        <Dialog open={false}>
          <DialogContent>closed</DialogContent>
        </Dialog>
      </ModalActivityProvider>,
    );
    expect(screen.getByLabelText("modal count")).toHaveTextContent("0");
  });

  it("fails explicitly when registration is used outside the provider", () => {
    expect(() => renderToString(<Registration />)).toThrow("ModalActivityProvider");
  });
});

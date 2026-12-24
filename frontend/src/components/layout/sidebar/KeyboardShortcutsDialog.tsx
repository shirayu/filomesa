import { useMemo, useState } from "react";
import { useTranslation } from "react-i18next";
import { DetailModalTemplate } from "@/components/layout/modal-templates";
import { RouteDisplayIcon } from "@/components/RouteDisplayIcon";
import { Button } from "@/components/ui/button";
import { OpenInNewTabLink } from "@/components/ui/open-in-new-tab-link";
import { getRouteDisplayTone } from "@/constants/route-meta";
import { ROUTES } from "@/constants/routes.gen";
import { useKeyboardShortcuts } from "@/hooks/ui/keyboard/useKeyboardShortcuts";
import { cn } from "@/lib/utils";
import { KeyboardShortcutsContent } from "./KeyboardShortcutsContent";

interface KeyboardShortcutsDialogProps {
  className?: string;
}

export const KeyboardShortcutsDialog = ({ className }: KeyboardShortcutsDialogProps) => {
  const { t } = useTranslation();
  const [open, setOpen] = useState(false);
  const openDialogDescription = t("chat.shortcuts.openShortcuts");
  const keyboardTone = getRouteDisplayTone(ROUTES.KEYBOARD_SHORTCUTS);

  const keyboardShortcuts = useMemo(
    () => [
      {
        key: "/",
        ctrlKey: true,
        allowInEditable: true,
        action: () => setOpen(true),
        description: openDialogDescription,
      },
      {
        key: "/",
        metaKey: true,
        allowInEditable: true,
        action: () => setOpen(true),
        description: openDialogDescription,
      },
    ],
    [openDialogDescription],
  );

  useKeyboardShortcuts({
    shortcuts: keyboardShortcuts,
  });

  return (
    <>
      <Button
        variant="ghost"
        size="icon-sm"
        type="button"
        onClick={() => setOpen(true)}
        className={cn("text-muted-foreground hover:text-foreground", className)}
        title={t("chat.shortcuts.title")}
      >
        <RouteDisplayIcon route={ROUTES.KEYBOARD_SHORTCUTS} className={cn("h-4 w-4", keyboardTone.icon)} />
      </Button>

      <DetailModalTemplate
        open={open}
        onOpenChange={setOpen}
        route={ROUTES.KEYBOARD_SHORTCUTS}
        title={t("chat.shortcuts.title")}
        width="lg"
        headerActions={<OpenInNewTabLink to={ROUTES.KEYBOARD_SHORTCUTS} />}
      >
        {open && <KeyboardShortcutsContent />}
      </DetailModalTemplate>
    </>
  );
};

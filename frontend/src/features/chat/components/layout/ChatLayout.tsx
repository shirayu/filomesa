import { cloneElement, isValidElement, type ReactNode, useCallback, useEffect, useState } from "react";
import { Card, CardContent, CardHeader } from "@/components/ui/card";
import { Sheet, SheetContent } from "@/components/ui/sheet";
import { type MobileParametersTab, useMobileParameters } from "@/hooks/useMobileParameters";
import { cn } from "@/lib/utils";

interface ChatLayoutProps {
  header: ReactNode;
  messageList: ReactNode;
  workflowInteractionBar?: ReactNode;
  composer: {
    content: ReactNode;
    notice?: ReactNode;
  };
  floatingElements?: ReactNode;
  parametersPanel: ReactNode;
  parametersPanelPinned?: boolean;
}

export const ChatLayout = ({
  header,
  messageList,
  workflowInteractionBar,
  composer,
  floatingElements,
  parametersPanel,
  parametersPanelPinned = true,
}: ChatLayoutProps) => {
  const [isMobileParametersOpen, setIsMobileParametersOpen] = useState(false);
  const [mobileParametersTab, setMobileParametersTab] = useState<MobileParametersTab>("workflows");
  const { registerToggle } = useMobileParameters();

  const handleOpenMobileParameters = useCallback((tab?: MobileParametersTab) => {
    if (tab) {
      setMobileParametersTab(tab);
    }
    setIsMobileParametersOpen(true);
  }, []);

  useEffect(() => {
    registerToggle(handleOpenMobileParameters);
  }, [handleOpenMobileParameters, registerToggle]);

  // Clone parametersPanel as pinned for mobile
  const mobileParametersPanel =
    isValidElement(parametersPanel) && "props" in parametersPanel
      ? cloneElement(
          parametersPanel as React.ReactElement<{
            isPinned?: boolean;
            onPinnedChange?: (pinned: boolean) => void;
            defaultTab?: MobileParametersTab;
          }>,
          {
            isPinned: true,
            onPinnedChange: undefined,
            defaultTab: mobileParametersTab,
          },
        )
      : parametersPanel;

  return (
    <div className={cn("relative flex h-full flex-col lg:flex-row", parametersPanelPinned && "lg:gap-4")}>
      <div className="flex min-h-0 min-w-0 flex-1 flex-col">
        <Card className="flex flex-1 flex-col min-h-0 overflow-hidden border-none shadow-none">
          <CardHeader className="flex-shrink-0 space-y-2 p-2 lg:space-y-3 lg:p-3" data-testid="chat-layout-header">
            {header}
          </CardHeader>
          <CardContent className="relative flex min-h-0 flex-1 flex-col border-none p-0">
            {messageList}
            {workflowInteractionBar}
            {floatingElements}
            {composer.notice}
            {composer.content}
          </CardContent>
        </Card>
      </div>

      {/* Desktop Parameters Panel */}
      <div className="hidden lg:block">{parametersPanel}</div>

      {/* Mobile Parameters Sheet */}
      <Sheet open={isMobileParametersOpen} onOpenChange={setIsMobileParametersOpen}>
        <SheetContent
          side="right"
          className="w-80 max-w-[calc(100vw-var(--safe-area-inset-left)-var(--safe-area-inset-right))] p-0"
          data-testid="chat-parameters-sheet"
        >
          {mobileParametersPanel}
        </SheetContent>
      </Sheet>
    </div>
  );
};

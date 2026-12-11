import { PanelRightOpen } from "lucide-react";
import { type ReactNode, useCallback, useEffect } from "react";
import { useTranslation } from "react-i18next";
import { Button } from "@/components/ui/button";
import { TempChatBanner } from "@/features/chat/components/TempChatBanner";
import type { ChatBranchNavigatorProps } from "@/features/chat/messages/branch/ChatBranchNavigator";
import type { SessionDepartureCommand } from "@/features/chat/sessions/sessionDeparture";
import { useMobileModelSelect } from "@/hooks/useMobileModelSelect";
import { useMobileParameters } from "@/hooks/useMobileParameters";
import { useDateTime } from "@/lib/datetime";
import { BranchControls } from "./BranchControls";
import { ChatHeaderModelSelector } from "./ChatHeaderModelSelector";
import type {
  ChatHeaderModelAnnotationsProps,
  ChatHeaderModelCatalogStatusProps,
  ChatHeaderModelRuntimeControlsProps,
  ChatHeaderModelSelectionProps,
  ChatHeaderModelSelectorToggleRegistrationProps,
} from "./ChatHeaderModelSelector.types";
import type { TitleEditorIdentityProps, TitleEditorInputsProps } from "./TitleEditorSection";
import { getFallbackTitle, TitleEditorSection } from "./TitleEditorSection";
import { useMobilePanelVisibility } from "./useMobilePanelVisibility";

export interface ChatHeaderModelSelectorSlotProps {
  modelSelection: ChatHeaderModelSelectionProps;
  modelAnnotations: ChatHeaderModelAnnotationsProps;
  runtimeControls: ChatHeaderModelRuntimeControlsProps;
  catalogStatus: ChatHeaderModelCatalogStatusProps;
  toggleRegistration?: ChatHeaderModelSelectorToggleRegistrationProps;
  modelMemoTrigger?: ReactNode;
}

export interface ChatHeaderTitleControlsProps {
  titleIdentity: Omit<TitleEditorIdentityProps, "fallbackTitle">;
  titleEditorInputs: TitleEditorInputsProps;
  titleActions?: ReactNode;
  onDeleteSession?: SessionDepartureCommand;
  onTempChatTitleChange: (title: string | null) => void;
}

export interface ChatHeaderBranchControlsProps {
  branchNavigator: Omit<ChatBranchNavigatorProps, "hasContent"> & { hasContent: boolean };
  hasBranchMessages: boolean;
  onCopyBranchContent: () => void;
}

export interface ChatHeaderParametersToggleProps {
  isPinned: boolean;
  onPinnedChange?: (pinned: boolean) => void;
  onPeekOpenChange?: (peekOpen: boolean) => void;
}

export type ChatHeaderProps = {
  showTempBanner: boolean;
  modelSelector: ChatHeaderModelSelectorSlotProps;
  titleControls: ChatHeaderTitleControlsProps;
  branchControls: ChatHeaderBranchControlsProps;
  parametersToggle: ChatHeaderParametersToggleProps;
};

export const ChatHeader = ({
  showTempBanner,
  modelSelector,
  titleControls,
  branchControls,
  parametersToggle,
}: ChatHeaderProps) => {
  const { t } = useTranslation();
  const { formatDisplay } = useDateTime();
  const { openParameters } = useMobileParameters();
  const mobilePanel = useMobilePanelVisibility();
  const { registerToggle: registerMobilePanelToggle } = useMobileModelSelect();

  useEffect(() => {
    registerMobilePanelToggle(mobilePanel.toggle);
  }, [mobilePanel.toggle, registerMobilePanelToggle]);

  const { branchNavigator, hasBranchMessages, onCopyBranchContent } = branchControls;

  const fallbackTitle = getFallbackTitle(
    titleControls.titleIdentity.sessionInfo,
    formatDisplay,
    t("chat.sessions.untitled"),
  );

  const renderBranchControls = useCallback(
    () => (
      <BranchControls
        branchNavigator={branchNavigator}
        hasBranchMessages={hasBranchMessages}
        onCopyBranchContent={onCopyBranchContent}
        t={t}
      />
    ),
    [branchNavigator, hasBranchMessages, onCopyBranchContent, t],
  );

  return (
    <>
      {showTempBanner ? <TempChatBanner /> : null}

      <div className="flex min-w-0 flex-col gap-2 md:gap-3">
        <div className={mobilePanel.isVisible ? "order-1 md:order-2" : "hidden md:order-2 md:block"}>
          <TitleEditorSection
            titleIdentity={{ ...titleControls.titleIdentity, fallbackTitle }}
            titleEditorInputs={titleControls.titleEditorInputs}
            titleActions={titleControls.titleActions}
            onDeleteSession={titleControls.onDeleteSession}
            onTempChatTitleChange={titleControls.onTempChatTitleChange}
            renderBranchControls={renderBranchControls}
            t={t}
          />
        </div>
        <div className="order-2 flex min-w-0 flex-col gap-2 md:order-1 md:flex-row md:flex-wrap md:items-center md:gap-3">
          <ChatHeaderModelSelector
            modelSelection={modelSelector.modelSelection}
            modelAnnotations={modelSelector.modelAnnotations}
            runtimeControls={modelSelector.runtimeControls}
            catalogStatus={modelSelector.catalogStatus}
            chrome={{
              toggleRegistration: modelSelector.toggleRegistration,
              mobilePanel: { isVisible: mobilePanel.isVisible, onShow: mobilePanel.show },
              slots: { modelMemoTrigger: modelSelector.modelMemoTrigger },
              t,
            }}
          />
          {!parametersToggle.isPinned && (
            <Button
              type="button"
              variant="ghost"
              size="icon-sm"
              className="hidden shrink-0 lg:inline-flex"
              onFocus={() => parametersToggle.onPeekOpenChange?.(true)}
              onPointerEnter={() => parametersToggle.onPeekOpenChange?.(true)}
              data-testid="chat-parameters-open-trigger"
              aria-label={t("chat.parameters.title")}
              title={t("chat.parameters.title")}
            >
              <PanelRightOpen className="h-4 w-4" />
            </Button>
          )}
          <Button
            type="button"
            variant="ghost"
            size="icon-sm"
            className="hidden shrink-0 md:inline-flex md:ml-auto lg:hidden"
            onClick={() => openParameters("workflows")}
            data-testid="chat-parameters-mobile-open-trigger"
            aria-label={t("chat.parameters.title")}
            title={t("chat.parameters.title")}
          >
            <PanelRightOpen className="h-4 w-4" />
          </Button>
        </div>
      </div>
    </>
  );
};

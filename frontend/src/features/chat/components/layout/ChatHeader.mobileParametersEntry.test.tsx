import { fireEvent, render, screen } from "@testing-library/react";
import { useEffect } from "react";
import { describe, expect, it, vi } from "vitest";
import { createEmptyTestTree } from "@/features/chat/test-utils/builders";
import { MobileParametersProvider, useMobileParameters } from "@/hooks/useMobileParameters";
import { ChatHeader, type ChatHeaderProps } from "./ChatHeader";

vi.mock("react-i18next", () => ({
  useTranslation: () => ({ t: (key: string) => key }),
}));
vi.mock("@/lib/datetime", () => ({
  useDateTime: () => ({ formatDisplay: () => "" }),
}));
vi.mock("@/hooks/useMobileModelSelect", () => ({
  useMobileModelSelect: () => ({ registerToggle: vi.fn() }),
}));
vi.mock("./ChatHeaderModelSelector", () => ({ ChatHeaderModelSelector: () => <div /> }));
vi.mock("./TitleEditorSection", () => ({
  TitleEditorSection: () => <div />,
  getFallbackTitle: () => "",
}));
vi.mock("./BranchControls", () => ({ BranchControls: () => <div /> }));

const Registrant = ({ onOpen }: { onOpen: (tab?: string) => void }) => {
  const { registerToggle } = useMobileParameters();
  useEffect(() => {
    registerToggle(onOpen);
  }, [onOpen, registerToggle]);
  return null;
};

// Child sections are mocked, so these values only need to satisfy the prop types.
const createProps = (isPinned: boolean): ChatHeaderProps => ({
  showTempBanner: false,
  modelSelector: {
    modelSelection: {
      sortedModels: [],
      selectedModel: null,
      runningModels: new Set(),
      lockedModels: new Set(),
      isLoadingModels: false,
      onSelectModel: vi.fn(),
    },
    modelAnnotations: { getModelPreference: () => null, modelLabelDefinitions: [] },
    runtimeControls: {
      modelState: { isOn: false, isLocked: false, isLoading: false, providerFailureState: null },
      onToggleModelPower: vi.fn(),
      onAcquireModelLease: vi.fn(),
      onReleaseCurrentTabModelLease: vi.fn(),
      onReleaseAllModelLeases: async () => "released",
      onRefreshModels: vi.fn(),
    },
    catalogStatus: {
      availability: null,
      partialErrors: [],
      queryError: null,
      hasReceivedData: true,
      canConfigureProviders: false,
    },
  },
  titleControls: {
    titleIdentity: { isTempMode: false, tempChatTitle: null },
    titleEditorInputs: {
      canSendMessage: false,
      selectedModelForTitle: null,
      messages: [],
      automationWorkflows: [],
    },
    onTempChatTitleChange: vi.fn(),
  },
  branchControls: {
    branchNavigator: { tree: createEmptyTestTree(), activeMessageId: null, onSelectNode: vi.fn(), hasContent: false },
    hasBranchMessages: false,
    onCopyBranchContent: vi.fn(),
  },
  parametersToggle: { isPinned },
});

describe("ChatHeader mobile parameters entry", () => {
  it.each([true, false])("opens the workflows panel from the entry button (pinned=%s)", (isPinned) => {
    const onOpen = vi.fn();
    const props = createProps(isPinned);

    render(
      <MobileParametersProvider>
        <Registrant onOpen={onOpen} />
        <ChatHeader {...props} />
      </MobileParametersProvider>,
    );

    fireEvent.click(screen.getByTestId("chat-parameters-mobile-open-trigger"));

    expect(onOpen).toHaveBeenCalledWith("workflows");
  });
});

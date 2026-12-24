import type { ReactNode } from "react";
import { ApplicationSidebarSlotsProvider } from "@/components/layout/application-sidebar-slots";
import { ModelAnnotationPopoverProvider } from "@/components/ModelAnnotationPopover";
import { ModelSelectorPortProvider } from "@/components/model-selector";
import { ModelSelect as ChatModelSelect } from "@/features/chat/components/layout/ModelSelect";
import { useModelSelectorState as useChatModelSelectorState } from "@/features/chat/components/layout/useModelSelectorState";
import { GlobalSearchContext } from "@/hooks/globalSearchContext";
import type { ModelAnnotationPopoverProps } from "@/types/modelAnnotation";

const ModelAnnotationPopoverFixture = ({ children }: ModelAnnotationPopoverProps) => (
  <div data-testid="model-annotation-popover">{children}</div>
);

export const TestApplicationComposition = ({ children }: { children: ReactNode }) => (
  <ModelAnnotationPopoverProvider component={ModelAnnotationPopoverFixture}>
    <ApplicationSidebarSlotsProvider value={{ renderSessionList: () => null, renderQuickActions: () => null }}>
      <ModelSelectorPortProvider
        // biome-ignore lint/nursery/useReactCompiler: hooks are injected through the composition port and stay the same for its lifetime
        value={{ ModelSelect: ChatModelSelect, useModelSelectorState: useChatModelSelectorState }}
      >
        <GlobalSearchContext.Provider value={{ openSearch: () => undefined, closeSearch: () => undefined }}>
          {children}
        </GlobalSearchContext.Provider>
      </ModelSelectorPortProvider>
    </ApplicationSidebarSlotsProvider>
  </ModelAnnotationPopoverProvider>
);

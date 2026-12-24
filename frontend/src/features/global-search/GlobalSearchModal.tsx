import { Search } from "lucide-react";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { PickerModalTemplate } from "@/components/layout/modal-templates";
import { ClearableSearchInput } from "@/components/ui/clearable-search-input";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { useAdjustStateOnChange } from "@/hooks/useAdjustStateOnChange";
import type { GlobalSearchTab } from "@/hooks/useGlobalSearch";
import { ChatSearchTab } from "./ChatSearchTab";
import { SettingsSearchTab } from "./SettingsSearchTab";

interface GlobalSearchModalProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  initialTab: GlobalSearchTab;
}

/**
 * The single global search modal: one search box and two tabs (chat messages, settings). Body
 * content is gated by `open` so hidden-dialog content never mounts a search hook. See
 * docs/frontend/architecture/ui.md for ownership.
 */
export const GlobalSearchModal = ({ open, onOpenChange, initialTab }: GlobalSearchModalProps) => {
  const { t } = useTranslation();
  const [query, setQuery] = useState("");
  const [activeTab, setActiveTab] = useState<GlobalSearchTab>(initialTab);

  // Each openSearch() call re-seeds the query/tab: the modal instance persists across opens
  // (lazy-loaded once), so a fresh open must not carry over the previous session's state.
  const resetOnOpen = () => {
    if (open) {
      setActiveTab(initialTab);
      setQuery("");
    }
  };
  useAdjustStateOnChange(open, resetOnOpen);
  useAdjustStateOnChange(initialTab, resetOnOpen);

  const handleOpenChange = (nextOpen: boolean) => {
    onOpenChange(nextOpen);
    if (!nextOpen) {
      setQuery("");
    }
  };

  const handleClose = () => {
    handleOpenChange(false);
  };

  return (
    <PickerModalTemplate
      open={open}
      onOpenChange={handleOpenChange}
      category="chat"
      icon={Search}
      title={t("globalSearch.modal.title")}
      width="lg"
    >
      {open && (
        <div className="space-y-3">
          <ClearableSearchInput
            autoFocus
            value={query}
            onValueChange={setQuery}
            placeholder={t("globalSearch.search.placeholder")}
            aria-label={t("globalSearch.search.placeholder")}
            data-testid="global-search-input"
          />
          <Tabs
            value={activeTab}
            onValueChange={(value) => {
              if (value === "chat" || value === "settings") setActiveTab(value);
            }}
          >
            <TabsList>
              <TabsTrigger value="chat">{t("globalSearch.tabs.chat")}</TabsTrigger>
              <TabsTrigger value="settings">{t("globalSearch.tabs.settings")}</TabsTrigger>
            </TabsList>
            <TabsContent value="chat">
              <ChatSearchTab query={query} onNavigateToResult={handleClose} />
            </TabsContent>
            <TabsContent value="settings">
              <SettingsSearchTab query={query} onNavigateToResult={handleClose} />
            </TabsContent>
          </Tabs>
        </div>
      )}
    </PickerModalTemplate>
  );
};

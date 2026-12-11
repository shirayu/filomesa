import { useMemo } from "react";
import { useTranslation } from "react-i18next";
import { PageSection } from "@/components/layout/body/panels";
import { ScrollArea } from "@/components/ui/scroll-area";
import {
  CHAT_SHORTCUT_DEFINITIONS,
  CHAT_SHORTCUT_DISPLAY_ONLY,
  type ChatShortcutCategory,
  GLOBAL_SEARCH_SHORTCUT,
} from "@/constants/chatShortcuts";
import type { VisualCategory } from "@/constants/visual-categories";

const MAC_PLATFORM_TOKENS = ["Mac", "iPhone", "iPad", "iPod"];

const isMacPlatform = () => {
  if (typeof navigator === "undefined") return false;
  const platformSignal = navigator.platform ?? navigator.userAgent;
  return MAC_PLATFORM_TOKENS.some((token) => platformSignal.includes(token));
};

const filterKeysForPlatform = (keys: string[][], isMac: boolean): string[][] => {
  const filtered = keys.filter(
    (combo) => combo.includes(isMac ? "Cmd" : "Ctrl") || (!combo.includes("Cmd") && !combo.includes("Ctrl")),
  );
  return filtered.length > 0 ? filtered : keys;
};

const CATEGORY_ORDER: ChatShortcutCategory[] = ["composing", "navigation", "general"];

const CATEGORY_VISUAL: Record<ChatShortcutCategory, VisualCategory> = {
  composing: "shortcutsComposing",
  navigation: "shortcutsNavigation",
  general: "shortcutsGeneral",
};

const KeyGroup = ({ keys }: { keys: string[] }) => (
  <div className="flex items-center gap-1">
    {keys.map((key, index) => {
      const displayKey = key === "ArrowDown" ? "\u2193" : key === "ArrowUp" ? "\u2191" : key;
      return (
        <div key={`${keys.join("+")}-${key}`} className="flex items-center gap-1">
          <kbd className="rounded-md border border-border bg-muted px-2 py-1 text-xs font-medium text-foreground">
            {displayKey}
          </kbd>
          {index < keys.length - 1 && <span className="text-[10px] text-muted-foreground">+</span>}
        </div>
      );
    })}
  </div>
);

const ShortcutRow = ({ description, keys }: { description: string; keys: string[][] }) => (
  <tr className="border-b last:border-b-0">
    <th scope="row" className="w-2/5 py-3 pr-4 align-top text-left text-sm font-medium text-foreground">
      {description}
    </th>
    <td className="py-3 align-top">
      <div className="flex flex-col gap-2 text-xs text-muted-foreground md:items-start">
        {keys.map((keyCombo) => (
          <div key={keyCombo.join("+")} className="flex items-center gap-2">
            <KeyGroup keys={keyCombo} />
          </div>
        ))}
      </div>
    </td>
  </tr>
);

/**
 * Shared body for the Keyboard shortcuts modal and its fixed page; only the wrapper
 * (Dialog vs. page layout) differs, so this table is not duplicated between them.
 */
export const KeyboardShortcutsContent = () => {
  const { t } = useTranslation();
  const openDialogDescription = t("chat.shortcuts.openShortcuts");
  const isMac = useMemo(() => isMacPlatform(), []);
  const definitionList = useMemo(
    () => [...CHAT_SHORTCUT_DEFINITIONS, GLOBAL_SEARCH_SHORTCUT, ...CHAT_SHORTCUT_DISPLAY_ONLY],
    [],
  );

  const categorizedShortcuts = useMemo(() => {
    const groups = new Map<ChatShortcutCategory, { description: string; keys: string[][] }[]>();
    groups.set("general", [
      {
        description: openDialogDescription,
        keys: filterKeysForPlatform(
          [
            ["Ctrl", "/"],
            ["Cmd", "/"],
          ],
          isMac,
        ),
      },
    ]);

    for (const definition of definitionList) {
      const entry = {
        description: t(definition.descriptionKey),
        keys: filterKeysForPlatform(
          definition.variants.map((variant) => variant.keys),
          isMac,
        ),
      };
      const existing = groups.get(definition.category) ?? [];
      existing.push(entry);
      groups.set(definition.category, existing);
    }

    return CATEGORY_ORDER.map((category) => ({
      category,
      title: t(`chat.shortcuts.category.${category}`),
      shortcuts: groups.get(category) ?? [],
    })).filter((group) => group.shortcuts.length > 0);
  }, [definitionList, isMac, openDialogDescription, t]);

  return (
    <ScrollArea className="max-h-[70vh]">
      <div className="flex flex-col gap-6">
        {categorizedShortcuts.map((group) => (
          <PageSection
            key={group.category}
            header={{
              title: group.title,
              category: CATEGORY_VISUAL[group.category],
            }}
            contentClassName="pl-4"
          >
            <table className="w-full border-separate border-spacing-0">
              <caption className="sr-only">{group.title}</caption>
              <thead>
                <tr>
                  <th scope="col" className="sr-only">
                    {t("chat.shortcuts.columnAction")}
                  </th>
                  <th scope="col" className="sr-only">
                    {t("chat.shortcuts.columnKeys")}
                  </th>
                </tr>
              </thead>
              <tbody>
                {group.shortcuts.map((shortcut) => (
                  <ShortcutRow key={shortcut.description} description={shortcut.description} keys={shortcut.keys} />
                ))}
              </tbody>
            </table>
          </PageSection>
        ))}
      </div>
    </ScrollArea>
  );
};

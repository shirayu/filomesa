import { Check, ChevronDown } from "lucide-react";
import { useMemo, useState } from "react";
import { useTranslation } from "react-i18next";
import { Button } from "@/components/ui/button";
import { ClearableSearchInput } from "@/components/ui/clearable-search-input";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import {
  TEXT_ATTACHMENT_SYNTAX_ALIASES,
  TEXT_ATTACHMENT_SYNTAXES,
  type TextAttachmentSyntax,
} from "@/features/chat/attachments/textAttachmentSyntax";
import { cn } from "@/lib/utils";

interface TextAttachmentSyntaxComboboxProps {
  value: TextAttachmentSyntax;
  onValueChange: (value: TextAttachmentSyntax) => void;
  className?: string;
}

const matchesQuery = (candidate: TextAttachmentSyntax, label: string, query: string): boolean => {
  const normalized = query.trim().toLowerCase();
  if (normalized.length === 0) return true;
  if (label.toLowerCase().includes(normalized)) return true;
  if (candidate.toLowerCase().includes(normalized)) return true;
  return TEXT_ATTACHMENT_SYNTAX_ALIASES[candidate].some((alias) => alias.toLowerCase().includes(normalized));
};

/**
 * Searchable syntax picker: a lightweight Popover + Input + manual substring
 * filter rather than a cmdk-based Command palette, since there is no
 * existing `components/ui/command.tsx` / cmdk dependency in this repo and
 * the candidate list is small (~12 items). UI only: the closed syntax value
 * set stays owned by textAttachmentSyntax.ts, and i18n labels stay inlined
 * at this call site per the project's dynamic-i18n-key lint constraint.
 */
export function TextAttachmentSyntaxCombobox({ value, onValueChange, className }: TextAttachmentSyntaxComboboxProps) {
  const { t } = useTranslation();
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");

  const labelFor = (candidate: TextAttachmentSyntax) => t(`chat.attachment.editor.syntax.${candidate}`);

  const filtered = useMemo(
    () =>
      TEXT_ATTACHMENT_SYNTAXES.filter((candidate) =>
        matchesQuery(candidate, t(`chat.attachment.editor.syntax.${candidate}`), query),
      ),
    [query, t],
  );

  const handleOpenChange = (next: boolean) => {
    setOpen(next);
    if (!next) setQuery("");
  };

  const handleSelect = (candidate: TextAttachmentSyntax) => {
    onValueChange(candidate);
    setOpen(false);
    setQuery("");
  };

  return (
    <Popover open={open} onOpenChange={handleOpenChange}>
      <PopoverTrigger asChild>
        <Button
          type="button"
          variant="outline"
          role="combobox"
          aria-expanded={open}
          aria-label={t("chat.attachment.editor.syntaxLabel")}
          className={cn("w-48 justify-between font-normal", className)}
        >
          {labelFor(value)}
          <ChevronDown className="h-4 w-4 shrink-0 opacity-50" />
        </Button>
      </PopoverTrigger>
      <PopoverContent className="w-48 p-0" align="start">
        <div className="border-b border-border p-2">
          <ClearableSearchInput
            autoFocus
            value={query}
            onValueChange={setQuery}
            placeholder={t("chat.attachment.editor.syntaxSearchPlaceholder")}
            className="h-8"
          />
        </div>
        <div role="listbox" aria-label={t("chat.attachment.editor.syntaxLabel")} className="max-h-64 overflow-auto p-1">
          {filtered.map((candidate) => (
            <button
              key={candidate}
              type="button"
              role="option"
              aria-selected={candidate === value}
              onClick={() => handleSelect(candidate)}
              className="flex w-full items-center gap-2 rounded-sm px-2 py-1.5 text-left text-sm hover:bg-accent hover:text-accent-foreground"
            >
              <Check className={cn("h-4 w-4 shrink-0", candidate === value ? "opacity-100" : "opacity-0")} />
              {labelFor(candidate)}
            </button>
          ))}
          {filtered.length === 0 && (
            <div className="px-2 py-1.5 text-sm text-muted-foreground">
              {t("chat.attachment.editor.syntaxNoResults")}
            </div>
          )}
        </div>
      </PopoverContent>
    </Popover>
  );
}

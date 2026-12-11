import { ExternalLink } from "lucide-react";
import { useTranslation } from "react-i18next";
import { Button } from "@/components/ui/button";

interface OpenInNewTabLinkProps {
  to: string;
  className?: string;
}

/**
 * Shared "open as page in a new tab" affordance for modals that have a fixed-page
 * counterpart (Notifications, Search Messages, Keyboard shortcuts), so the link markup
 * and label are not duplicated across each modal.
 *
 * Uses a plain <a> instead of react-router's Link: NotificationCenter is mounted by
 * NotificationSystemProvider outside of <Router> in App.tsx, so a router-aware Link would
 * throw ("Cannot destructure property 'basename' ...") the moment this renders there. A
 * plain anchor works regardless of whether a Router is present, so this component stays
 * safe to reuse from other modals without depending on their position in the tree.
 */
export const OpenInNewTabLink = ({ to, className }: OpenInNewTabLinkProps) => {
  const { t } = useTranslation();
  const label = t("common.actions.openInNewTab");

  return (
    <Button asChild type="button" variant="ghost" size="icon-sm" className={className}>
      <a href={to} target="_blank" rel="noopener noreferrer" aria-label={label} title={label}>
        <ExternalLink className="h-3.5 w-3.5" />
      </a>
    </Button>
  );
};

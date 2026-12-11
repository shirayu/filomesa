import { Copy } from "lucide-react";
import { Button } from "@/components/ui/button";
import {
  ChatBranchNavigator,
  type ChatBranchNavigatorProps,
} from "@/features/chat/messages/branch/ChatBranchNavigator";

interface BranchControlsProps {
  branchNavigator: Omit<ChatBranchNavigatorProps, "hasContent"> & { hasContent: boolean };
  hasBranchMessages: boolean;
  onCopyBranchContent: () => void;
  t: (key: string) => string;
}

export const BranchControls = ({ branchNavigator, hasBranchMessages, onCopyBranchContent, t }: BranchControlsProps) => (
  <>
    <ChatBranchNavigator {...branchNavigator} />
    <Button
      variant="ghost"
      size="icon-sm"
      type="button"
      onClick={onCopyBranchContent}
      disabled={!hasBranchMessages}
      aria-label={t("chat.branchNavigator.copyBranch")}
      title={t("chat.branchNavigator.copyBranch")}
    >
      <Copy className="h-4 w-4" />
    </Button>
  </>
);

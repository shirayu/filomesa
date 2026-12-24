import { Info } from "lucide-react";
import type { ReactNode } from "react";
import { useTranslation } from "react-i18next";
import { Button } from "@/components/ui/button";
import { Popover, PopoverCloseButton, PopoverContent, PopoverTrigger } from "@/components/ui/popover";

interface MessageInfoButtonProps {
  children: ReactNode;
}

/**
 * Explicit trigger that wraps message diagnostic information.
 */
export const MessageInfoButton = ({ children }: MessageInfoButtonProps) => {
  const { t } = useTranslation();

  return (
    <Popover>
      <PopoverTrigger asChild>
        <Button
          variant="ghost"
          size="icon-sm"
          className="contextual-action-fine touch-target rounded-none"
          aria-label={t("chat.messageDetails.viewDetails")}
          data-prevent-edit
        >
          <Info className="h-3 w-3" />
        </Button>
      </PopoverTrigger>
      <PopoverContent
        side="right"
        className="max-h-[min(32rem,var(--radix-popover-content-available-height,32rem))] w-[36rem] max-w-[calc(100vw-2rem)] overflow-y-auto"
        data-prevent-edit
      >
        <PopoverCloseButton closeLabel={t("common.actions.close")} />
        {children}
      </PopoverContent>
    </Popover>
  );
};

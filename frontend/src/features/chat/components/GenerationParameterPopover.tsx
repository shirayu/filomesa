import { SlidersHorizontal } from "lucide-react";
import { lazy, Suspense } from "react";
import { useTranslation } from "react-i18next";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Popover, PopoverTrigger } from "@/components/ui/popover";
import { Tooltip, TooltipContent, TooltipProvider, TooltipTrigger } from "@/components/ui/tooltip";
import type { GenerationParameterPopoverContentProps } from "./GenerationParameterPopoverContent";

const GenerationParameterPopoverContent = lazy(() =>
  import("./GenerationParameterPopoverContent").then((module) => ({
    default: module.GenerationParameterPopoverContent,
  })),
);

export type GenerationParameterPopoverProps = GenerationParameterPopoverContentProps;

export const GenerationParameterPopover = (props: GenerationParameterPopoverProps) => {
  const { t } = useTranslation();
  const activeOverrideCount =
    props.parameters.filter((p) => p.origin !== "recommended").length +
    (props.historyRange.historyMessageCount === null ? 0 : 1) +
    (props.structuredOutput?.isActive ? 1 : 0);
  const contentProps: GenerationParameterPopoverContentProps = props;

  return (
    <Popover>
      <TooltipProvider delayDuration={0}>
        <Tooltip>
          <TooltipTrigger asChild>
            <PopoverTrigger asChild>
              <Button
                type="button"
                variant="ghost"
                size="icon-lg"
                className="relative"
                aria-label={t("chat.parameters.generation.openPopover")}
                data-testid="generation-parameter-popover-trigger"
              >
                <SlidersHorizontal className="h-5 w-5" />
                {activeOverrideCount > 0 ? (
                  <Badge
                    variant="default"
                    className="absolute -right-1 -top-1 h-4 min-w-4 justify-center rounded-full px-1 text-[10px] leading-none"
                  >
                    {activeOverrideCount}
                  </Badge>
                ) : null}
              </Button>
            </PopoverTrigger>
          </TooltipTrigger>
          <TooltipContent>
            <p>{t("chat.parameters.generation.openPopover")}</p>
          </TooltipContent>
        </Tooltip>
      </TooltipProvider>
      <Suspense fallback={null}>
        <GenerationParameterPopoverContent {...contentProps} />
      </Suspense>
    </Popover>
  );
};

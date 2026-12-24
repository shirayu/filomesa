import { Check, Copy } from "lucide-react";
import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { Button } from "@/components/ui/button";
import { MARKDOWN_COPY_FEEDBACK_DURATION_MS } from "@/constants/ui";
import { useAdjustStateOnChange } from "@/hooks/useAdjustStateOnChange";
import { useTimeoutScheduler } from "@/hooks/useTimeoutScheduler";
import { copyToClipboard } from "@/utils/clipboard";

interface SetupCommandCodeProps {
  command: string;
}

export function SetupCommandCode({ command }: SetupCommandCodeProps) {
  const { t } = useTranslation();
  const [highlightedHtml, setHighlightedHtml] = useState("");
  const [copied, setCopied] = useState(false);
  const copyFeedbackTimer = useTimeoutScheduler();

  useAdjustStateOnChange(command, () => {
    setHighlightedHtml("");
    setCopied(false);
  });

  useEffect(() => {
    let cancelled = false;
    const highlightCommand = async () => {
      try {
        const { getSingletonHighlighter } = await import("shiki");
        const highlighter = await getSingletonHighlighter({
          themes: ["github-dark"],
          langs: ["bash"],
        });
        const html = highlighter.codeToHtml(command, {
          lang: "bash",
          theme: "github-dark",
        });
        if (!cancelled) setHighlightedHtml(html);
      } catch {
        if (!cancelled) setHighlightedHtml("");
      }
    };

    void highlightCommand();
    return () => {
      cancelled = true;
    };
  }, [command]);

  const handleCopy = async () => {
    try {
      await copyToClipboard(command);
      setCopied(true);
      copyFeedbackTimer.schedule(() => setCopied(false), MARKDOWN_COPY_FEEDBACK_DURATION_MS);
    } catch (error) {
      console.error("Failed to copy setup command:", error);
    }
  };

  return (
    <div className="mt-2 overflow-hidden rounded-md border border-border/60 bg-[#0d1117] font-mono text-xs">
      <div className="flex items-center justify-between border-b border-border/60 bg-[#161b22] px-3 py-1 text-[#8b949e]">
        <span>Terminal</span>
        <Button
          type="button"
          variant="ghost"
          size="sm"
          className="h-6 px-1.5 text-[#8b949e] hover:bg-[#30363d] hover:text-[#e6edf3]"
          onClick={handleCopy}
          aria-label={copied ? t("setup.handoff.copiedCommand") : t("setup.handoff.copyCommand")}
          title={copied ? t("setup.handoff.copiedCommand") : t("setup.handoff.copyCommand")}
        >
          {copied ? <Check aria-hidden="true" className="size-3" /> : <Copy aria-hidden="true" className="size-3" />}
        </Button>
      </div>
      <div className="overflow-x-auto px-3 py-2 [&_pre]:!m-0 [&_pre]:!bg-transparent [&_pre]:!p-0">
        {highlightedHtml ? (
          <div
            // biome-ignore lint/security/noDangerouslySetInnerHtml: Shiki codeToHtml output only; the localized command is the only input.
            dangerouslySetInnerHTML={{ __html: highlightedHtml }}
          />
        ) : (
          <code className="text-[#e6edf3]">{command}</code>
        )}
      </div>
    </div>
  );
}

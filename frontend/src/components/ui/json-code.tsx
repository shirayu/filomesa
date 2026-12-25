import { useEffect, useState } from "react";
import { cn } from "@/lib/utils";

const WRAP_CLASS = "whitespace-pre-wrap break-words font-mono";

/**
 * Syntax-highlighted JSON. Highlights the string directly instead of going through Markdown, so
 * preprocessing such as math delimiter repair cannot alter the content.
 */
export const JsonCode = ({ code, className }: { code: string; className?: string }) => {
  const [highlighted, setHighlighted] = useState<{ code: string; html: string } | null>(null);

  useEffect(() => {
    let cancelled = false;

    const highlight = async () => {
      try {
        const { getSingletonHighlighter } = await import("shiki");
        const highlighter = await getSingletonHighlighter({ themes: ["one-dark-pro"], langs: ["json"] });
        const html = highlighter.codeToHtml(code, { lang: "json", theme: "one-dark-pro" });
        if (!cancelled) setHighlighted({ code, html });
      } catch (error) {
        console.error("Failed to highlight JSON:", error);
      }
    };

    void highlight();

    return () => {
      cancelled = true;
    };
  }, [code]);

  const boxClass = cn("overflow-auto rounded border border-border/40 text-[10px]", className);

  // Plain text until the highlighter is ready, and never the HTML of an earlier value.
  if (highlighted?.code !== code) {
    return <pre className={cn(boxClass, WRAP_CLASS, "bg-muted/60 p-2")}>{code}</pre>;
  }

  return (
    <div
      className={cn(
        boxClass,
        "[&_pre]:p-2 [&_pre]:whitespace-pre-wrap [&_pre]:break-words [&_pre]:[font-size:inherit] [&_pre]:[line-height:inherit] [&_code]:[font-size:inherit]",
      )}
      // biome-ignore lint/security/noDangerouslySetInnerHtml: Shiki codeToHtml output only; the input is escaped
      dangerouslySetInnerHTML={{ __html: highlighted.html }}
    />
  );
};

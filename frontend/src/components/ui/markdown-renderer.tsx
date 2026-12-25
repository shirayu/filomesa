import { createMathPlugin } from "@streamdown/math";
import { Check, Copy } from "lucide-react";
import { type ComponentProps, type ReactNode, useCallback, useEffect, useMemo, useState } from "react";
import { useTranslation } from "react-i18next";
import { type Components, defaultRehypePlugins, Streamdown, useIsCodeFenceIncomplete } from "streamdown";
import { Button } from "@/components/ui/button";
import { MARKDOWN_COPY_FEEDBACK_DURATION_MS } from "@/constants/ui";
import { useAdjustStateOnChange } from "@/hooks/useAdjustStateOnChange";
import { useTimeoutScheduler } from "@/hooks/useTimeoutScheduler";
import { copyToClipboard } from "@/utils/clipboard";
import { getMarkdownNodeStart, highlightMarkdownChildren } from "@/utils/highlightMarkdown";
import { normalizeProtocolRelativeImageSources, withMarkdownImagePolicy } from "@/utils/markdownImage";
import { splitOnWhitespace } from "@/utils/whitespace";

export interface MarkdownProps {
  children: string;
  className?: string;
  isStreaming?: boolean;
  highlightQuery?: string;
  highlightActiveMatchStart?: number;
}

const mathPlugin = createMathPlugin({ singleDollarTextMath: true });
const rehypePlugins = withMarkdownImagePolicy(defaultRehypePlugins, window.location.origin);

const CodeBlock = ({
  children,
  className,
  highlightQuery,
  highlightedCode,
}: {
  children?: ReactNode;
  className?: string;
  highlightQuery?: string;
  highlightedCode?: ReactNode;
}) => {
  const { t } = useTranslation();
  const [copied, setCopied] = useState(false);
  const copyFeedbackTimer = useTimeoutScheduler();
  const [highlightedHtml, setHighlightedHtml] = useState<string>("");
  const isIncomplete = useIsCodeFenceIncomplete();
  const languageToken = splitOnWhitespace(className || "").find((token) => token.startsWith("language-"));
  const language = languageToken?.slice("language-".length) || "";
  const rawCodeString = String(children);
  const codeString = rawCodeString.endsWith("\n") ? rawCodeString.slice(0, -1) : rawCodeString;
  const lines = codeString.split("\n");

  const handleCopy = async () => {
    try {
      await copyToClipboard(codeString);
      setCopied(true);
      copyFeedbackTimer.schedule(() => setCopied(false), MARKDOWN_COPY_FEEDBACK_DURATION_MS);
    } catch (error) {
      console.error("Failed to copy code:", error);
    }
  };

  const canHighlight = Boolean(language) && !isIncomplete && !highlightQuery;
  useAdjustStateOnChange(canHighlight, () => {
    if (!canHighlight) setHighlightedHtml("");
  });

  useEffect(() => {
    if (!language || isIncomplete || highlightQuery) return;

    let cancelled = false;

    const highlightCode = async () => {
      try {
        const { getSingletonHighlighter } = await import("shiki");
        const highlighter = await getSingletonHighlighter({
          themes: ["one-dark-pro"],
          langs: [language],
        });
        const html = highlighter.codeToHtml(codeString, {
          lang: language,
          theme: "one-dark-pro",
        });
        if (!cancelled) {
          setHighlightedHtml(html);
        }
      } catch (error) {
        console.error("Failed to highlight code:", error);
        if (!cancelled) {
          setHighlightedHtml("");
        }
      }
    };

    void highlightCode();

    return () => {
      cancelled = true;
    };
  }, [codeString, highlightQuery, language, isIncomplete]);

  return (
    <div className="code-block-wrapper" style={{ backgroundColor: "#282c34", minWidth: 0, maxWidth: "100%" }}>
      <div
        className="flex items-center justify-between border-b border-border px-3 py-1"
        style={{ backgroundColor: "#21252b" }}
      >
        <span className="text-xs text-gray-400 font-mono">{language}</span>
        <Button
          variant="ghost"
          size="sm"
          onClick={handleCopy}
          className="h-6 px-1.5 text-gray-400 hover:text-gray-200 hover:bg-gray-700"
          aria-label={t("chat.actions.copyCode")}
          title={t("chat.actions.copyCode")}
        >
          {copied ? <Check className="h-3 w-3" /> : <Copy className="h-3 w-3" />}
        </Button>
      </div>
      <div className="code-block-body">
        {!isIncomplete && (
          <div className="code-block-line-numbers">
            {lines.map((_, i) => (
              <div
                key={`line-${
                  // biome-ignore lint/suspicious/noArrayIndexKey: Line numbers are stable
                  i
                }`}
              >
                {i + 1}
              </div>
            ))}
          </div>
        )}
        {highlightedHtml && !highlightQuery ? (
          <div
            className="code-block-content [&_pre]:!whitespace-pre-wrap [&_code]:!whitespace-pre-wrap [&_pre]:!break-words [&_code]:!break-words"
            // biome-ignore lint/security/noDangerouslySetInnerHtml: Shiki codeToHtml output only; user HTML is never passed through
            dangerouslySetInnerHTML={{ __html: highlightedHtml }}
          />
        ) : (
          <pre className="code-block-content [&]:!whitespace-pre-wrap [&]:!break-words">
            <code>{highlightedCode ?? codeString}</code>
          </pre>
        )}
      </div>
    </div>
  );
};

const MarkdownRenderer = ({ children, isStreaming, highlightQuery, highlightActiveMatchStart }: MarkdownProps) => {
  const highlightChildren = useCallback(
    (value: ReactNode, node?: { position?: unknown }): ReactNode =>
      highlightMarkdownChildren(value, {
        sourceText: children,
        query: highlightQuery,
        activeMatchStart: highlightActiveMatchStart,
        sourceStart: getMarkdownNodeStart(node),
      }),
    [children, highlightActiveMatchStart, highlightQuery],
  );
  const renderCodeBlock = useCallback(
    ({ children: codeChildren, className: codeClassName, node }: ComponentProps<"code"> & { node?: unknown }) => {
      const codeString = String(codeChildren).endsWith("\n") ? String(codeChildren).slice(0, -1) : String(codeChildren);
      const codeStart = children.indexOf(codeString, getMarkdownNodeStart(node));
      return (
        <CodeBlock
          className={codeClassName}
          highlightQuery={highlightQuery}
          highlightedCode={
            highlightQuery
              ? highlightMarkdownChildren(codeString, {
                  sourceText: children,
                  query: highlightQuery,
                  activeMatchStart: highlightActiveMatchStart,
                  sourceStart: codeStart === -1 ? 0 : codeStart,
                })
              : undefined
          }
        >
          {codeChildren}
        </CodeBlock>
      );
    },
    [children, highlightActiveMatchStart, highlightQuery],
  );
  const components = useMemo<Components>(
    () => ({
      code: renderCodeBlock,
      inlineCode: ({ children }) => (
        <code className="bg-muted px-1.5 py-0.5 rounded text-sm font-mono break-all">{children}</code>
      ),
      blockquote: ({ children: bqChildren, node }) => (
        <blockquote className="border-l-4 border-border pl-4 italic my-4">
          {highlightChildren(bqChildren, node)}
        </blockquote>
      ),
      table: ({ children: tableChildren }) => (
        <div className="overflow-x-auto my-4">
          <table className="w-full border-collapse border border-border">{tableChildren}</table>
        </div>
      ),
      th: ({ children: thChildren, node }) => (
        <th className="border border-border px-3 py-2 bg-muted font-semibold text-left">
          {highlightChildren(thChildren, node)}
        </th>
      ),
      td: ({ children: tdChildren, node }) => (
        <td className="border border-border px-3 py-2">{highlightChildren(tdChildren, node)}</td>
      ),
      ul: ({ children: ulChildren, node }) => (
        <ul className="list-disc list-inside space-y-1 my-3">{highlightChildren(ulChildren, node)}</ul>
      ),
      ol: ({ children: olChildren, node }) => (
        <ol className="list-decimal list-inside space-y-1 my-3">{highlightChildren(olChildren, node)}</ol>
      ),
      h1: ({ children: h1Children, node }) => (
        <h1 className="text-2xl font-bold mb-4 mt-6">{highlightChildren(h1Children, node)}</h1>
      ),
      h2: ({ children: h2Children, node }) => (
        <h2 className="text-xl font-bold mb-3 mt-5">{highlightChildren(h2Children, node)}</h2>
      ),
      h3: ({ children: h3Children, node }) => (
        <h3 className="text-lg font-bold mb-2 mt-4">{highlightChildren(h3Children, node)}</h3>
      ),
      h4: ({ children: h4Children, node }) => (
        <h4 className="text-base font-bold mb-2 mt-3">{highlightChildren(h4Children, node)}</h4>
      ),
      h5: ({ children: h5Children, node }) => (
        <h5 className="text-sm font-bold mb-1 mt-2">{highlightChildren(h5Children, node)}</h5>
      ),
      h6: ({ children: h6Children, node }) => (
        <h6 className="text-xs font-bold mb-1 mt-2">{highlightChildren(h6Children, node)}</h6>
      ),
      p: ({ children: pChildren, node }) => (
        <p className="mb-3 leading-relaxed">{highlightChildren(pChildren, node)}</p>
      ),
      a: ({ children: aChildren, href, node }) => (
        <a href={href} className="text-primary underline hover:no-underline" target="_blank" rel="noopener noreferrer">
          {highlightChildren(aChildren, node)}
        </a>
      ),
    }),
    [highlightChildren, renderCodeBlock],
  );

  return (
    <Streamdown
      isAnimating={isStreaming}
      linkSafety={{ enabled: false }}
      plugins={{ math: mathPlugin }}
      components={components}
      rehypePlugins={rehypePlugins}
    >
      {normalizeProtocolRelativeImageSources(children, window.location.protocol)}
    </Streamdown>
  );
};

export default MarkdownRenderer;

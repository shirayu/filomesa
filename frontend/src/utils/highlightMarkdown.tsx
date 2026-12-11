import { Children, cloneElement, isValidElement, type ReactElement, type ReactNode } from "react";
import { highlightText } from "./highlight";

type SearchableProps = { children?: ReactNode; node?: unknown };

export type MarkdownHighlightOptions = {
  sourceText: string;
  query?: string;
  activeMatchStart?: number;
  sourceStart?: number;
};

const isRecord = (value: unknown): value is Record<string, unknown> => typeof value === "object" && value !== null;

const getOffset = (node: unknown, boundary: "start" | "end"): number | undefined => {
  if (!isRecord(node)) return undefined;
  const position = node.position;
  if (!isRecord(position)) return undefined;
  const offsetNode = position[boundary];
  if (!isRecord(offsetNode)) return undefined;
  return typeof offsetNode.offset === "number" ? offsetNode.offset : undefined;
};

const findTextStart = (sourceText: string, text: string, from: number): number => {
  const found = sourceText.indexOf(text, from);
  return found === -1 ? from : found;
};

const getTextLength = (value: ReactNode): number =>
  Children.toArray(value).reduce<number>((length, child) => {
    if (typeof child === "string") return length + child.length;
    if (isValidElement<SearchableProps>(child)) return length + getTextLength(child.props.children);
    return length;
  }, 0);

/** Highlights Markdown text nodes while retaining the source offsets used by message search. */
export const highlightMarkdownChildren = (
  children: ReactNode,
  { sourceText, query, activeMatchStart, sourceStart = 0 }: MarkdownHighlightOptions,
): ReactNode => {
  if (!query?.trim()) return children;

  let cursor = sourceStart;
  return Children.map(children, (child) => {
    if (typeof child === "string") {
      const childStart = findTextStart(sourceText, child, cursor);
      cursor = childStart + child.length;
      const activeStart = activeMatchStart === undefined ? undefined : activeMatchStart - childStart;
      return highlightText(child, query, { exactQuery: true, activeMatchStart: activeStart });
    }

    if (!isValidElement<SearchableProps>(child)) return child;

    const nodeStart = getOffset(child.props.node, "start") ?? cursor;
    const highlightedChildren = highlightMarkdownChildren(child.props.children, {
      sourceText,
      query,
      activeMatchStart,
      sourceStart: nodeStart,
    });
    const nodeEnd = getOffset(child.props.node, "end");
    cursor = nodeEnd ?? Math.max(cursor, nodeStart + getTextLength(child.props.children));
    return cloneElement(child as ReactElement<SearchableProps>, { children: highlightedChildren });
  });
};

export const getMarkdownNodeStart = (node: unknown): number => getOffset(node, "start") ?? 0;

import type { ReactNode } from "react";
import { useMemo, useState } from "react";
import { Markdown } from "@/components/ui/markdown";
import { isDecisionMessage } from "@/features/chat/decision/decisionMessagePolicy";
import { MESSAGE_ROLE } from "@/types/api/contracts.gen";
import type { MessageBodyProps } from "./MessageBody.contracts";
import { StructuredOutputUnparseableNotice } from "./MessageStructuredOutputNotice";
import { STRUCTURED_OUTPUT_VIEW, StructuredOutputTabs, type StructuredOutputView } from "./MessageStructuredOutputTabs";
import {
  createStructuredOutputStreamProjector,
  isStructuredOutputStreaming,
  resolveStructuredOutputDisplay,
  resolveStructuredOutputSchemaText,
  STRUCTURED_OUTPUT_DISPLAY_KIND,
} from "./structuredOutputDisplay";

export const MessageTextBody = ({
  message,
  displayText,
  renderedDisplayText,
  search,
}: {
  message: MessageBodyProps["message"];
  displayText: string;
  renderedDisplayText: ReactNode;
  search: MessageBodyProps["interaction"]["search"];
}) => {
  const [structuredView, setStructuredView] = useState<StructuredOutputView>(STRUCTURED_OUTPUT_VIEW.FORMATTED);
  const projector = useMemo(() => createStructuredOutputStreamProjector(), []);
  const streamingStructured = isStructuredOutputStreaming(message);
  const projection = streamingStructured && !search?.query ? projector.project(displayText) : null;
  if (displayText.length === 0 && isDecisionMessage(message)) return null;
  if (message.role !== MESSAGE_ROLE.ASSISTANT) {
    return <div className="whitespace-pre-wrap break-words overflow-wrap-anywhere">{renderedDisplayText}</div>;
  }
  // Search indexes the raw text, so an active search always shows the raw text.
  const structured = search?.query ? null : resolveStructuredOutputDisplay(message, displayText);
  const formattedText =
    projection?.kind === "provisional"
      ? projection.formattedText
      : structured?.kind === STRUCTURED_OUTPUT_DISPLAY_KIND.FORMATTED
        ? structured.formattedText
        : null;
  if (formattedText !== null) {
    return (
      <StructuredOutputTabs
        view={structuredView}
        onViewChange={setStructuredView}
        formattedText={formattedText}
        rawText={displayText}
        schemaText={resolveStructuredOutputSchemaText(message)}
        isProvisional={projection?.kind === "provisional"}
      />
    );
  }
  return (
    <>
      <Markdown
        isStreaming={message.isStreaming}
        highlightQuery={search?.query}
        highlightActiveMatchStart={search?.activeMatchStart ?? undefined}
      >
        {displayText}
      </Markdown>
      {structured?.kind === STRUCTURED_OUTPUT_DISPLAY_KIND.UNPARSEABLE && <StructuredOutputUnparseableNotice />}
    </>
  );
};

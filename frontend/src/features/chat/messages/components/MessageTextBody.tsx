import type { ReactNode } from "react";
import { useMemo, useState } from "react";
import { Markdown } from "@/components/ui/markdown";
import { isDecisionMessage } from "@/features/chat/decision/decisionMessagePolicy";
import { MESSAGE_ROLE } from "@/types/api/contracts.gen";
import type { MessageBodyProps } from "./MessageBody.contracts";
import {
  STRUCTURED_OUTPUT_VIEW,
  StructuredOutputProvisionalHeader,
  StructuredOutputUnparseableNotice,
  type StructuredOutputView,
  StructuredOutputViewToggle,
} from "./MessageStructuredOutputNotice";
import {
  createStructuredOutputStreamProjector,
  isStructuredOutputStreaming,
  resolveStructuredOutputDisplay,
  STRUCTURED_OUTPUT_DISPLAY_KIND,
  toJsonCodeFence,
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
  if (projection?.kind === "provisional") {
    const showFormatted = structuredView === STRUCTURED_OUTPUT_VIEW.FORMATTED;
    return (
      <>
        <StructuredOutputProvisionalHeader view={structuredView} onViewChange={setStructuredView} />
        <Markdown isStreaming>{showFormatted ? toJsonCodeFence(projection.formattedText) : displayText}</Markdown>
      </>
    );
  }
  if (structured?.kind === STRUCTURED_OUTPUT_DISPLAY_KIND.FORMATTED) {
    const showFormatted = structuredView === STRUCTURED_OUTPUT_VIEW.FORMATTED;
    return (
      <>
        <StructuredOutputViewToggle view={structuredView} onViewChange={setStructuredView} />
        <Markdown isStreaming={false}>
          {showFormatted ? toJsonCodeFence(structured.formattedText) : displayText}
        </Markdown>
      </>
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

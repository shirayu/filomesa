import { lazy, Suspense } from "react";
import { Textarea } from "@/components/ui/textarea";

export type JsonEditorSurfaceProps = {
  value: string;
  onChange: (value: string) => void;
  ariaLabel: string;
  isInvalid?: boolean;
  describedBy?: string;
  placeholder?: string;
};

const JsonCodeMirror = lazy(() =>
  import("@/components/ui/json-code-mirror").then((module) => ({ default: module.JsonCodeMirror })),
);

/** Loads CodeMirror on first use; the field stays editable as plain text until then. */
export const JsonEditorSurface = (props: JsonEditorSurfaceProps) => (
  <Suspense
    fallback={
      <Textarea
        className="font-mono text-xs"
        value={props.value}
        onChange={(event) => props.onChange(event.target.value)}
        placeholder={props.placeholder}
        spellCheck={false}
        aria-label={props.ariaLabel}
        aria-invalid={props.isInvalid ?? false}
        aria-describedby={props.describedBy}
      />
    }
  >
    <JsonCodeMirror {...props} />
  </Suspense>
);

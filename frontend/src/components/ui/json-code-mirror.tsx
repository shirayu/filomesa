import { json } from "@codemirror/lang-json";
import CodeMirror, { EditorView, ExternalChange, type ReactCodeMirrorRef } from "@uiw/react-codemirror";
import { useLayoutEffect, useRef } from "react";
import type { JsonEditorSurfaceProps } from "@/components/ui/json-editor-surface";

export const JsonCodeMirror = ({
  value,
  onChange,
  ariaLabel,
  isInvalid = false,
  describedBy,
  placeholder,
}: JsonEditorSurfaceProps) => {
  const editorRef = useRef<ReactCodeMirrorRef>(null);

  // The wrapper postpones replacing the text for a while after typing, which makes reformatting look
  // ignored and lets the late replacement overwrite newer input. Apply a differing value immediately.
  useLayoutEffect(() => {
    const view = editorRef.current?.view;
    if (!view || view.state.doc.toString() === value) return;
    view.dispatch({
      changes: { from: 0, to: view.state.doc.length, insert: value },
      annotations: ExternalChange.of(true),
    });
  }, [value]);

  // On the editable element itself; props on the wrapper would not reach assistive technology.
  const contentAttributes = EditorView.contentAttributes.of({
    "aria-label": ariaLabel,
    "aria-invalid": String(isInvalid),
    ...(describedBy === undefined ? {} : { "aria-describedby": describedBy }),
  });

  return (
    <CodeMirror
      ref={editorRef}
      value={value}
      onChange={onChange}
      placeholder={placeholder}
      extensions={[json(), EditorView.lineWrapping, contentAttributes]}
      // Tab keeps moving focus, so the field is not a keyboard trap inside dialogs and popovers.
      indentWithTab={false}
      basicSetup={{ lineNumbers: false, foldGutter: false, highlightActiveLine: false }}
      className="overflow-hidden rounded-md border border-input bg-background text-xs [&_.cm-content]:min-h-20 [&_.cm-scroller]:max-h-60 [&_.cm-scroller]:font-mono"
    />
  );
};

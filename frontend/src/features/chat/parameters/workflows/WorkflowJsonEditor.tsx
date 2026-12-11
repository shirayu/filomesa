import { json } from "@codemirror/lang-json";
import CodeMirror, { EditorView } from "@uiw/react-codemirror";

interface WorkflowJsonEditorProps {
  value: string;
  onChange: (value: string) => void;
  isLineWrapEnabled: boolean;
  ariaLabel: string;
}

export const WorkflowJsonEditor = ({ value, onChange, isLineWrapEnabled, ariaLabel }: WorkflowJsonEditorProps) => {
  const extensions = isLineWrapEnabled ? [json(), EditorView.lineWrapping] : [json()];

  return (
    <CodeMirror
      value={value}
      onChange={onChange}
      extensions={extensions}
      basicSetup={{
        foldGutter: true,
        highlightActiveLine: true,
        lineNumbers: true,
      }}
      aria-label={ariaLabel}
      data-testid="workflow-json-editor"
      className="h-full text-xs [&_.cm-editor]:h-full [&_.cm-gutters]:border-r-border [&_.cm-gutters]:bg-muted/30 [&_.cm-scroller]:font-mono"
    />
  );
};

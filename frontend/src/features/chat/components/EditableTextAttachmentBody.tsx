import CodeMirror, { EditorView } from "@uiw/react-codemirror";
import { useTranslation } from "react-i18next";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { SheetFooter } from "@/components/ui/sheet";
import { resolveTextAttachmentSyntaxExtension } from "@/features/chat/attachments/textAttachmentSyntaxExtensions";
import { cn } from "@/lib/utils";
import { TextAttachmentEditorHeader } from "./TextAttachmentEditorHeader";
import type { UseTextAttachmentEditorStateReturn } from "./useTextAttachmentEditorState";

interface EditableTextAttachmentBodyProps {
  editor: UseTextAttachmentEditorStateReturn;
  /** Cancel/close-affordance intent: caller may route this through discard confirmation. */
  onRequestClose: () => void;
  /**
   * Unconditional close after a successful save. Deliberately distinct from
   * onRequestClose: a successful save leaves the editor's own draft state
   * still differing from the (stable, pre-save) `item` prop passed in for
   * this sheet session, so routing a post-save close back through
   * onRequestClose's dirty check would incorrectly reopen the discard
   * confirmation dialog immediately after a successful Save.
   */
  onSaved: () => void;
  layout?: "sheet" | "inline";
  showExpandToggle?: boolean;
}

/**
 * Thin rendering container: lays out the header, CodeMirror body, syntax
 * combobox, and footer using state/actions owned by useTextAttachmentEditorState.
 * Does not compute state itself, does not own the discard dialog, and does
 * not know about Radix Sheet/Dialog APIs directly.
 *
 * Lazy-loaded by inline attachment editors so CodeMirror and its language
 * packages are not part of the main chat bundle until an editor opens.
 */
export function EditableTextAttachmentBody({
  editor,
  onRequestClose,
  onSaved,
  layout = "sheet",
  showExpandToggle = true,
}: EditableTextAttachmentBodyProps) {
  const { t } = useTranslation();
  const {
    draftText,
    draftFilename,
    syntax,
    errorReason,
    isExpanded,
    isDirty,
    setDraftText,
    setDraftFilename,
    setSyntax,
    setIsExpanded,
    save,
  } = editor;

  const extensions = [...resolveTextAttachmentSyntaxExtension(syntax), EditorView.lineWrapping];
  const canSave = draftText.trim().length > 0 && draftFilename.trim().length > 0 && isDirty;

  const handleSave = () => {
    const result = save();
    if (result.ok) {
      onSaved();
    }
  };

  const Footer = layout === "sheet" ? SheetFooter : "div";

  return (
    <>
      <TextAttachmentEditorHeader
        value={{ filename: draftFilename, sizeBytesSource: draftText, syntax }}
        actions={{
          onFilenameChange: setDraftFilename,
          onSyntaxChange: setSyntax,
          onToggleExpanded: () => setIsExpanded(!isExpanded),
        }}
        view={{ isExpanded, showExpandToggle, layout }}
      />

      {isDirty && (
        <div className="mt-2">
          <Badge variant="outline">{t("chat.attachment.editor.unsavedChanges")}</Badge>
        </div>
      )}

      <div className="my-3">
        <CodeMirror
          value={draftText}
          onChange={setDraftText}
          extensions={extensions}
          basicSetup={{ foldGutter: true, highlightActiveLine: true, lineNumbers: true }}
          aria-label={t("chat.attachment.editor.editorAriaLabel", { name: draftFilename })}
          className={cn(
            "overflow-auto rounded-md border border-border text-xs [&_.cm-editor]:h-full [&_.cm-scroller]:font-mono",
            layout === "inline" &&
              (isExpanded ? "h-[70vh] min-h-64 resize-y" : "max-h-[32vh] resize-y [&_.cm-editor]:min-h-40"),
            layout === "sheet" && (isExpanded ? "h-[70vh]" : "max-h-[60vh] [&_.cm-editor]:min-h-40"),
          )}
        />
      </div>

      {errorReason && (
        <Alert variant="destructive" className="mb-4">
          <AlertDescription>{t(`chat.attachment.editor.editRejection.${errorReason}`)}</AlertDescription>
        </Alert>
      )}

      <Footer className={layout === "sheet" ? undefined : "flex justify-end gap-2"}>
        <Button variant="outline" onClick={onRequestClose}>
          {t("chat.attachment.editor.cancel")}
        </Button>
        <Button onClick={handleSave} disabled={!canSave}>
          {t("chat.attachment.editor.save")}
        </Button>
      </Footer>
    </>
  );
}

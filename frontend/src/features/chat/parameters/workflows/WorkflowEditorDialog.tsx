import { Download, Upload } from "lucide-react";
import { lazy, Suspense, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Textarea } from "@/components/ui/textarea";
import { Tooltip, TooltipContent, TooltipProvider, TooltipTrigger } from "@/components/ui/tooltip";
import { cn } from "@/lib/utils";
import type { WorkflowId } from "@/types/semantic-types.gen";
import { toWorkflowMini62IdForDisplay } from "@/utils/workflowMini62Id";
import type { WorkflowDefinition } from "../../automation/types";
import type { InvalidWorkflowRecord } from "../../automation/usecases";
import { useWorkflowEditor } from "./useWorkflowEditor";
import { WorkflowDeleteDialog } from "./WorkflowDeleteDialog";
import { WorkflowEditorFormTab } from "./WorkflowEditorFormTab";
import { WorkflowUnsavedDialog } from "./WorkflowUnsavedDialog";

const WorkflowJsonEditor = lazy(async () => {
  const mod = await import("./WorkflowJsonEditor");
  return { default: mod.WorkflowJsonEditor };
});

interface WorkflowEditorDialogProps {
  open: boolean;
  /** Null = creating a new workflow */
  initial: WorkflowDefinition | null;
  initialInvalid?: InvalidWorkflowRecord | null;
  onSave: (input: unknown) => Promise<void>;
  onDelete?: (workflowId: WorkflowId) => Promise<void>;
  onClose: () => void;
}

export const WorkflowEditorDialog = ({
  open,
  initial,
  initialInvalid = null,
  onSave,
  onDelete,
  onClose,
}: WorkflowEditorDialogProps) => {
  const { t } = useTranslation();
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const titleRef = useRef<HTMLHeadingElement | null>(null);
  const [isLineWrapEnabled, setIsLineWrapEnabled] = useState(true);
  const {
    vm,
    jsonValue,
    setJsonValue,
    activeTab,
    updateVm,
    handleTabChange,
    handleSave,
    handleDelete,
    confirmDelete,
    handleClose,
    handleExport,
    handleImportFile,
    showUnsaved,
    setShowUnsaved,
    showDeleteConfirm,
    setShowDeleteConfirm,
    validationErrors,
  } = useWorkflowEditor(open, initial, initialInvalid, onSave, onDelete, onClose);
  const workflowId = initial?.id ?? initialInvalid?.id ?? vm.id;

  const handleFileChange = (event: React.ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    if (!file) return;
    const reader = new FileReader();
    reader.onload = (e) => {
      const content = e.target?.result;
      if (typeof content === "string") handleImportFile(content);
    };
    reader.readAsText(file);
    event.target.value = "";
  };
  const deleteDialogWorkflowName =
    initial?.name ||
    (initial ? toWorkflowMini62IdForDisplay(initial.id) : "") ||
    (initialInvalid ? toWorkflowMini62IdForDisplay(initialInvalid.id) : "");
  return (
    <>
      <Dialog
        open={open}
        onOpenChange={(isOpen) => {
          if (!isOpen) handleClose();
        }}
      >
        {/* lint: dialog-purpose - editor; lint: modal-template-exempt - workflow editor is a full-height workspace with custom toolbar and focus handling */}
        <DialogContent
          className={cn(
            "flex h-[85vh] w-[min(92vw,72rem)] max-w-none flex-col gap-0 p-0",
            "max-sm:h-screen max-sm:max-h-screen max-sm:rounded-none",
          )}
          onOpenAutoFocus={(event) => {
            // Avoid focusing the first icon button on open, which unintentionally opens its tooltip.
            // Move focus into the dialog explicitly so it does not remain on the trigger element.
            event.preventDefault();
            titleRef.current?.focus();
          }}
          aria-describedby={undefined}
          headerActions={
            <>
              <TooltipProvider>
                <Tooltip>
                  <TooltipTrigger asChild>
                    <Button
                      type="button"
                      variant="ghost"
                      size="icon"
                      className="touch-target size-11 md:size-9"
                      onClick={() => handleExport(workflowId, activeTab)}
                      aria-label={t("chat.parameters.workflows.dialog.exportWorkflow")}
                      data-testid="export-workflow-button"
                    >
                      <Download className="h-4 w-4" />
                    </Button>
                  </TooltipTrigger>
                  <TooltipContent>
                    <p>{t("chat.parameters.workflows.dialog.exportWorkflow")}</p>
                  </TooltipContent>
                </Tooltip>
              </TooltipProvider>
              <TooltipProvider>
                <Tooltip>
                  <TooltipTrigger asChild>
                    <Button
                      type="button"
                      variant="ghost"
                      size="icon"
                      className="touch-target size-11 md:size-9"
                      onClick={() => fileInputRef.current?.click()}
                      aria-label={t("chat.parameters.workflows.dialog.importWorkflow")}
                      data-testid="import-workflow-button"
                    >
                      <Upload className="h-4 w-4" />
                    </Button>
                  </TooltipTrigger>
                  <TooltipContent>
                    <p>{t("chat.parameters.workflows.dialog.importWorkflow")}</p>
                  </TooltipContent>
                </Tooltip>
              </TooltipProvider>
              <input
                ref={fileInputRef}
                type="file"
                accept="application/json"
                className="hidden"
                onChange={handleFileChange}
                data-testid="import-workflow-file-input"
              />
            </>
          }
        >
          <DialogHeader className="shrink-0 px-4 pt-6 pb-3 sm:px-6">
            <DialogTitle ref={titleRef} tabIndex={-1} className="min-w-0">
              {initial
                ? t("chat.parameters.workflows.dialog.editTitle")
                : initialInvalid
                  ? t("chat.parameters.workflows.dialog.editTitle")
                  : t("chat.parameters.workflows.dialog.newTitle")}
            </DialogTitle>
          </DialogHeader>

          <Tabs value={activeTab} onValueChange={handleTabChange} className="flex flex-1 min-h-0 flex-col">
            <div className="px-6 shrink-0">
              {initialInvalid ? (
                <Alert variant="destructive" className="mb-3">
                  <AlertTitle>{t("chat.parameters.workflows.invalid.loadFailedTitle")}</AlertTitle>
                  <AlertDescription>{initialInvalid.reason}</AlertDescription>
                </Alert>
              ) : null}
              {validationErrors.length > 0 ? (
                <Alert variant="destructive" className="mb-3">
                  <AlertTitle>{t("chat.parameters.workflows.dialog.validation.title")}</AlertTitle>
                  <AlertDescription>
                    <ul className="list-disc pl-4">
                      {validationErrors.map((message) => (
                        <li key={message}>{message}</li>
                      ))}
                    </ul>
                  </AlertDescription>
                </Alert>
              ) : null}
              <TabsList className="h-auto min-w-0">
                <TabsTrigger value="form" className="touch-target min-h-11 px-3 text-xs" disabled={!!initialInvalid}>
                  {t("chat.parameters.workflows.dialog.uiModeTab")}
                </TabsTrigger>
                <TabsTrigger value="json" className="touch-target min-h-11 px-3 text-xs">
                  {t("chat.parameters.workflows.dialog.jsonModeTab")}
                </TabsTrigger>
              </TabsList>
            </div>
            <TabsContent value="form" className="mt-0 min-h-0 min-w-0 flex-1 overflow-x-hidden overflow-y-auto">
              <WorkflowEditorFormTab vm={vm} updateVm={updateVm} />
            </TabsContent>
            <TabsContent value="json" className="mt-0 flex min-h-0 min-w-0 flex-1 flex-col px-6 py-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <p className="text-xs text-muted-foreground">
                  {t("chat.parameters.workflows.dialog.jsonModeDescription")}
                </p>
                <Button
                  type="button"
                  size="sm"
                  variant="outline"
                  className="touch-target min-h-11 px-3 text-[11px]"
                  onClick={() => setIsLineWrapEnabled((prev) => !prev)}
                  data-testid="workflow-json-wrap-toggle"
                >
                  {isLineWrapEnabled
                    ? t("chat.parameters.workflows.dialog.lineWrapOn")
                    : t("chat.parameters.workflows.dialog.lineWrapOff")}
                </Button>
              </div>
              <div className="mt-2 min-h-0 flex-1 overflow-hidden rounded-md border border-input bg-background">
                {activeTab === "json" ? (
                  <Suspense
                    fallback={
                      <Textarea
                        className="h-full min-h-0 rounded-none border-0 font-mono text-xs"
                        value={jsonValue}
                        onChange={(e) => setJsonValue(e.target.value)}
                        aria-label={t("chat.parameters.workflows.editorLabel")}
                        data-testid="workflow-json-editor"
                      />
                    }
                  >
                    <WorkflowJsonEditor
                      value={jsonValue}
                      onChange={setJsonValue}
                      isLineWrapEnabled={isLineWrapEnabled}
                      ariaLabel={t("chat.parameters.workflows.editorLabel")}
                    />
                  </Suspense>
                ) : null}
              </div>
            </TabsContent>
          </Tabs>

          <DialogFooter className="flex shrink-0 flex-wrap items-center justify-between gap-3 border-t border-border px-4 py-4 sm:px-6 sm:justify-between">
            <div>
              {(initial || initialInvalid) && onDelete && (
                <Button
                  type="button"
                  variant="destructive"
                  size="sm"
                  className="touch-target min-h-11"
                  onClick={handleDelete}
                  data-testid="delete-workflow-button"
                >
                  {t("chat.parameters.workflows.dialog.delete")}
                </Button>
              )}
            </div>
            <div className="flex flex-wrap gap-2">
              <Button
                type="button"
                variant="outline"
                size="sm"
                className="touch-target min-h-11"
                onClick={handleClose}
                data-testid="cancel-workflow-button"
              >
                {t("chat.parameters.workflows.dialog.cancel")}
              </Button>
              <Button
                type="button"
                size="sm"
                className="touch-target min-h-11"
                onClick={() => void handleSave()}
                data-testid="save-workflow-button"
              >
                {t("chat.parameters.workflows.dialog.save")}
              </Button>
            </div>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      <WorkflowUnsavedDialog
        open={showUnsaved}
        onOpenChange={setShowUnsaved}
        onDiscard={() => {
          setShowUnsaved(false);
          onClose();
        }}
      />

      <WorkflowDeleteDialog
        open={showDeleteConfirm}
        onOpenChange={setShowDeleteConfirm}
        workflowName={deleteDialogWorkflowName}
        onConfirm={confirmDelete}
      />
    </>
  );
};

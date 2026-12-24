import { List, ListChecks, ScrollText, Workflow } from "lucide-react";
import { lazy, Suspense, useState } from "react";
import { useTranslation } from "react-i18next";
import { ScrollArea } from "@/components/ui/scroll-area";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { WorkflowExecutionPanel } from "@/features/chat/execution-history/WorkflowExecutionPanel";
import { useAdjustStateOnChange } from "@/hooks/useAdjustStateOnChange";
import type { MobileParametersTab } from "@/hooks/useMobileParameters";
import type { ParametersPanelTabs } from "../panel/ParametersPanel";
import { ActivityLogPanel } from "./ActivityLogPanel";
import { OutlinePanel } from "./OutlinePanel";
import { ParametersSidebarActions } from "./ParametersSidebarActions";

const WorkflowManager = lazy(() =>
  import("../workflows/WorkflowManager").then((module) => ({ default: module.WorkflowManager })),
);

type ParametersSidebarContentProps = {
  defaultTab?: MobileParametersTab;
  tabs?: ParametersPanelTabs;
  isPinned?: boolean;
  onPinToggle?: () => void;
  onCollapse?: () => void;
  onOverlayOpenChange?: (overlayKey: string, open: boolean) => void;
};

export const ParametersSidebarContent = ({
  defaultTab = "workflows",
  tabs,
  isPinned = true,
  onPinToggle,
  onCollapse,
  onOverlayOpenChange,
}: ParametersSidebarContentProps) => {
  const { workflow, activity, execution, outline } = tabs ?? {};
  const { t } = useTranslation();
  const [activeTab, setActiveTab] = useState<MobileParametersTab>(defaultTab);
  const workflows = workflow?.workflows ?? [];
  const invalidWorkflows = workflow?.invalidWorkflows ?? [];
  const activityLogs = activity?.logs ?? [];

  useAdjustStateOnChange(defaultTab, () => setActiveTab(defaultTab));

  return (
    <div className="flex min-h-0 flex-1 flex-col px-4">
      <Tabs
        value={activeTab}
        onValueChange={(value) => {
          if (value === "workflows" || value === "execution" || value === "debug-log" || value === "outline")
            setActiveTab(value);
        }}
        className="flex min-h-0 flex-1 flex-col py-4"
      >
        <div className="flex items-center gap-2">
          <TabsList className="grid flex-1 grid-cols-4 lg:grid-cols-3">
            <TabsTrigger
              value="workflows"
              aria-label={t("chat.parameters.workflowsTab")}
              title={t("chat.parameters.workflowsTab")}
            >
              <Workflow className="h-4 w-4" />
            </TabsTrigger>
            <TabsTrigger
              value="execution"
              aria-label={t("chat.parameters.executionTab")}
              title={t("chat.parameters.executionTab")}
            >
              <ListChecks className="h-4 w-4" />
            </TabsTrigger>
            <TabsTrigger value="debug-log" aria-label={t("chat.parameters.logTab")} title={t("chat.parameters.logTab")}>
              <ScrollText className="h-4 w-4" />
            </TabsTrigger>
            <TabsTrigger
              value="outline"
              className="lg:hidden"
              aria-label={t("chat.parameters.outlineTab")}
              title={t("chat.parameters.outlineTab")}
            >
              <List className="h-4 w-4" />
            </TabsTrigger>
          </TabsList>
          <ParametersSidebarActions isPinned={isPinned} onPinToggle={onPinToggle} onCollapse={onCollapse} />
        </div>
        <TabsContent value="workflows" className="mt-4 min-h-0 flex-1">
          <ScrollArea
            className="h-full [&_[data-radix-scroll-area-viewport]>div]:!block [&_[data-radix-scroll-area-viewport]>div]:!min-w-0 [&_[data-radix-scroll-area-viewport]>div]:!w-full"
            viewportClassName="overflow-x-hidden"
          >
            <div className="py-0.5">
              <Suspense
                fallback={
                  <div className="rounded-lg border border-dashed border-border/70 p-4 text-xs text-muted-foreground">
                    {t("chat.parameters.workflows.loading")}
                  </div>
                }
              >
                <WorkflowManager
                  data={{
                    workflows,
                    invalidWorkflows,
                  }}
                  canManage={workflow?.canManage ?? false}
                  actions={{
                    onCreateWorkflow: workflow?.createWorkflow,
                    onUpdateWorkflow: workflow?.updateWorkflow,
                    onDeleteWorkflow: workflow?.deleteWorkflow,
                    onSetWorkflowEnabled: workflow?.setWorkflowEnabled,
                    onReloadWorkflows: workflow?.reloadWorkflows,
                    getWorkflowRevision: workflow?.getWorkflowRevision,
                  }}
                  workflowTabActive={activeTab === "workflows"}
                  onOverlayOpenChange={onOverlayOpenChange}
                />
              </Suspense>
            </div>
          </ScrollArea>
        </TabsContent>
        <TabsContent value="debug-log" className="mt-4 min-h-0 flex-1">
          <ActivityLogPanel
            logs={activityLogs}
            onClear={activity?.clearLogs}
            sessionId={activity?.sessionId ?? null}
            isTempMode={activity?.isTempMode ?? false}
            onOverlayOpenChange={onOverlayOpenChange}
          />
        </TabsContent>
        <TabsContent value="execution" className="mt-4 flex min-h-0 flex-1 flex-col overflow-hidden">
          <div className="flex h-full min-h-0 min-w-0 flex-1 flex-col">
            <WorkflowExecutionPanel
              sessionId={execution?.sessionId ?? null}
              isTempMode={execution?.isTempMode ?? false}
            />
          </div>
        </TabsContent>
        <TabsContent value="outline" className="mt-4 min-h-0 flex-1 lg:hidden">
          <ScrollArea
            className="h-full [&_[data-radix-scroll-area-viewport]>div]:!block [&_[data-radix-scroll-area-viewport]>div]:!min-w-0 [&_[data-radix-scroll-area-viewport]>div]:!w-full"
            viewportClassName="overflow-x-hidden"
          >
            <div className="py-0.5">
              <OutlinePanel
                messages={outline?.messages ?? []}
                chatTree={outline?.chatTree ?? { roots: [], nodeMap: new Map() }}
                activeMessageId={outline?.activeMessageId ?? null}
                onJumpToMessage={outline?.onJumpToMessage ?? (() => {})}
              />
            </div>
          </ScrollArea>
        </TabsContent>
      </Tabs>
    </div>
  );
};

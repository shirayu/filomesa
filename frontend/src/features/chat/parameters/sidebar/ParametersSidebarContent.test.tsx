import { act, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import type { ActivityLogEntry } from "@/features/chat/activityLog/types";
import { buildSessionId } from "@/test/utils/semantic-type-builders";
import { ParametersSidebarContent } from "./ParametersSidebarContent";

vi.mock("react-i18next", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-i18next")>()),
  useTranslation: () => ({
    t: (key: string) => {
      const translations: Record<string, string> = {
        "chat.parameters.workflowsTab": "Workflows",
        "chat.parameters.executionTab": "Execution",
        "chat.parameters.logTab": "Log",
        "chat.parameters.outlineTab": "Outline",
        "chat.parameters.outline.empty": "No messages yet.",
      };
      return translations[key] ?? key;
    },
  }),
}));

vi.mock("@/components/ui/scroll-area", () => ({
  ScrollArea: ({ children }: { children: React.ReactNode }) => <div>{children}</div>,
}));

vi.mock("@/components/ui/tabs", () => ({
  Tabs: ({ children }: { children: React.ReactNode }) => <div>{children}</div>,
  TabsList: ({ children }: { children: React.ReactNode }) => <div>{children}</div>,
  TabsTrigger: ({
    children,
    value,
    className,
    "aria-label": ariaLabel,
  }: {
    children: React.ReactNode;
    value: string;
    className?: string;
    "aria-label"?: string;
  }) => (
    <button type="button" className={className} data-value={value} aria-label={ariaLabel}>
      {children}
    </button>
  ),
  TabsContent: ({ children }: { children: React.ReactNode }) => <div>{children}</div>,
}));

vi.mock("../workflows/WorkflowManager", () => ({
  WorkflowManager: () => <div data-testid="workflow-manager" />,
}));

vi.mock("./ActivityLogPanel", () => ({
  ActivityLogPanel: ({ logs }: { logs: readonly ActivityLogEntry[] }) => (
    <div data-testid="workflow-debug-panel">{logs.length} logs</div>
  ),
}));

vi.mock("@/features/chat/execution-history/WorkflowExecutionPanel", () => ({
  WorkflowExecutionPanel: ({ sessionId, isTempMode }: { sessionId: string | null; isTempMode: boolean }) => (
    <div data-testid="workflow-execution-panel">
      {sessionId ?? "none"}-{String(isTempMode)}
    </div>
  ),
}));

const baseWorkflowTab = {
  workflows: [],
  canManage: false,
};

const makeLog = (id: string): ActivityLogEntry => ({
  kind: "workflow",
  id,
  schema_version: 1,
  timestamp: new Date().toISOString(),
  trigger: "test",
  event: {},
  selectedWorkflowIds: [],
  trace: [],
  before: { context: {} },
  after: { context: {} },
});

describe("ParametersSidebarContent", () => {
  it("renders debug tab trigger even when logs are empty", async () => {
    await act(async () => {
      render(<ParametersSidebarContent tabs={{ workflow: baseWorkflowTab, activity: { logs: [] } }} />);
    });
    expect(screen.getByRole("button", { name: "Log" })).toBeInTheDocument();
  });

  it("renders execution tab trigger", () => {
    render(<ParametersSidebarContent tabs={{ workflow: baseWorkflowTab, activity: { logs: [] } }} />);
    expect(screen.getByRole("button", { name: "Execution" })).toBeInTheDocument();
  });

  it("renders workflows tab trigger", () => {
    render(<ParametersSidebarContent tabs={{ workflow: baseWorkflowTab, activity: { logs: [] } }} />);
    expect(screen.getByRole("button", { name: "Workflows" })).toBeInTheDocument();
  });

  it("renders outline tab trigger for mobile only", () => {
    render(<ParametersSidebarContent tabs={{ workflow: baseWorkflowTab, activity: { logs: [] } }} />);
    expect(screen.getByRole("button", { name: "Outline" })).toHaveClass("lg:hidden");
  });

  it("always renders ActivityLogPanel", () => {
    render(<ParametersSidebarContent tabs={{ workflow: baseWorkflowTab, activity: { logs: [makeLog("1")] } }} />);
    expect(screen.getByTestId("workflow-debug-panel")).toBeInTheDocument();
  });

  it("renders WorkflowExecutionPanel", () => {
    render(
      <ParametersSidebarContent
        tabs={{
          workflow: baseWorkflowTab,
          activity: { logs: [] },
          execution: { sessionId: buildSessionId(), isTempMode: false },
        }}
      />,
    );
    expect(screen.getByTestId("workflow-execution-panel")).toHaveTextContent(`${buildSessionId()}-false`);
  });

  it("keeps the sidebar content container shrinkable so debug logs remain reachable", () => {
    const { container } = render(
      <ParametersSidebarContent tabs={{ workflow: baseWorkflowTab, activity: { logs: [makeLog("1")] } }} />,
    );
    expect(container.firstElementChild).toHaveClass("min-h-0", "flex", "flex-col");
  });

  it("opens on the outline tab and renders the outline panel when defaultTab is outline", () => {
    render(
      <ParametersSidebarContent defaultTab="outline" tabs={{ workflow: baseWorkflowTab, activity: { logs: [] } }} />,
    );
    expect(screen.getByText("No messages yet.")).toBeInTheDocument();
  });
});

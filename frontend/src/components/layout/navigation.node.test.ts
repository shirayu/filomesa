import { describe, expect, it } from "vitest";
import { createNavigationInteraction } from "@/test/utils/events";
import { buildSidebarNavigationItems, createAdminNavigationItems, createNavigationItems } from "./navigation";

const t = (key: string) => key;

describe("navigation config", () => {
  it("builds chat navigation entries for default role", () => {
    const items = createNavigationItems(t);
    expect(items).toHaveLength(2);
    expect(items[0].label).toBe("chat.actions.newChat");
    expect(items[0].href).toBe("/chat");
    expect(items[1].href).toBe("/chat?temp=true");
  });

  it("filters admin navigation items by role", () => {
    const adminOnly = createAdminNavigationItems(t, "admin");
    expect(adminOnly).toHaveLength(1);
    expect(adminOnly[0]?.href).toBe("/admin");

    const nonAdmin = createAdminNavigationItems(t, "user");
    expect(nonAdmin).toHaveLength(0);
  });

  describe("buildSidebarNavigationItems", () => {
    const defaultItems = [
      { label: "chat.actions.newChat", icon: () => null },
      { label: "chat.actions.newTempChat", icon: () => null },
      { label: "other", icon: () => null },
    ];
    const mockCallbacks = {
      currentChatHref: "/chat?model=gpt-4",
      onOpenWorkflows: () => {},
      onOpenExecution: () => {},
      onOpenLog: () => {},
      onOpenOutline: () => {},
    };

    it("returns original items if not on chat workspace page", () => {
      const result = buildSidebarNavigationItems(
        defaultItems,
        {
          isChatWorkspacePage: false,
          isDesktopParametersVisible: false,
          isSidebarCollapsed: false,
          ...mockCallbacks,
        },
        t,
      );
      expect(result).toEqual(defaultItems);
    });

    it("returns original items if desktop parameters are visible", () => {
      const result = buildSidebarNavigationItems(
        defaultItems,
        {
          isChatWorkspacePage: true,
          isDesktopParametersVisible: true,
          isSidebarCollapsed: false,
          ...mockCallbacks,
        },
        t,
      );
      expect(result).toEqual(defaultItems);
    });

    it("returns original items if sidebar is collapsed", () => {
      const result = buildSidebarNavigationItems(
        defaultItems,
        {
          isChatWorkspacePage: true,
          isDesktopParametersVisible: false,
          isSidebarCollapsed: true,
          ...mockCallbacks,
        },
        t,
      );
      expect(result).toEqual(defaultItems);
    });

    it("inserts extra items immediately after newTempChat", () => {
      let workflowsCalled = false;
      const customCallbacks = {
        currentChatHref: "/chat?model=gpt-4",
        onOpenWorkflows: () => {
          workflowsCalled = true;
        },
        onOpenExecution: () => {},
        onOpenLog: () => {},
        onOpenOutline: () => {},
      };

      const result = buildSidebarNavigationItems(
        defaultItems,
        {
          isChatWorkspacePage: true,
          isDesktopParametersVisible: false,
          isSidebarCollapsed: false,
          ...customCallbacks,
        },
        t,
      );
      // newChat, newTempChat, workflows, execution, log, outline, other
      expect(result).toHaveLength(7);
      expect(result[0].label).toBe("chat.actions.newChat");
      expect(result[1].label).toBe("chat.actions.newTempChat");
      expect(result[2].label).toBe("chat.parameters.workflowsTab");
      expect(result[2].href).toBe("/chat?model=gpt-4#workflows");
      expect(result[3].label).toBe("chat.parameters.executionTab");
      expect(result[3].href).toBe("/chat?model=gpt-4#execution");
      expect(result[4].label).toBe("chat.parameters.logTab");
      expect(result[4].href).toBe("/chat?model=gpt-4#debug-log");
      expect(result[5].label).toBe("chat.parameters.outlineTab");
      expect(result[5].href).toBe("/chat?model=gpt-4#outline");
      expect(result[6].label).toBe("other");

      result[2].onClick?.(createNavigationInteraction());
      expect(workflowsCalled).toBe(true);
    });

    it("appends extra items to the end if newTempChat is not found", () => {
      const itemsWithoutTemp = [{ label: "chat.actions.newChat", icon: () => null }];
      const result = buildSidebarNavigationItems(
        itemsWithoutTemp,
        {
          isChatWorkspacePage: true,
          isDesktopParametersVisible: false,
          isSidebarCollapsed: false,
          ...mockCallbacks,
        },
        t,
      );
      expect(result).toHaveLength(5);
      expect(result[0].label).toBe("chat.actions.newChat");
      expect(result[1].label).toBe("chat.parameters.workflowsTab");
    });
  });
});

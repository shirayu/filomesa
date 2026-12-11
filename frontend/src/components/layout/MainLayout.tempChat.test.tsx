import { act, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import type { TempChatSaveResult } from "@/hooks/useTempChatSaveAction";
import { createNavigationInteraction } from "@/test/utils/events";
import {
  getNavigationItem,
  LocationProbe,
  mockRegisteredResetHandler,
  ResetRegistrant,
  renderMainLayout,
  SaveActionRegistrant,
  sidebarCalls,
  TEST_SESSION_ID,
} from "./MainLayout.testUtils";

describe("MainLayout temp chat", () => {
  it("adds save to chat action next to new temporary chat item", async () => {
    renderMainLayout({
      initialEntries: ["/chat?temp=true"],
      children: <SaveActionRegistrant />,
    });

    await waitFor(() => {
      const desktopSidebarWithAction = sidebarCalls.find((call) =>
        call.navigationItems?.some((item) => item.label === "chat.actions.newTempChat" && Boolean(item.trailingAction)),
      );
      expect(desktopSidebarWithAction).toBeTruthy();
    });
  });

  it("confirms the temp chat save action before invoking it", async () => {
    const user = userEvent.setup();
    const onSave = vi.fn();

    renderMainLayout({
      initialEntries: ["/chat?temp=true"],
      children: <SaveActionRegistrant onSave={onSave} />,
    });

    await user.click((await screen.findAllByTitle("chat.actions.saveToChat"))[0]);
    expect(screen.getByText("chat.actions.saveToChatConfirmTitle")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "chat.actions.saveToChatConfirm" }));
    expect(onSave).toHaveBeenCalledTimes(1);
  });

  it("does not open the temp chat save dialog while the save action is disabled", async () => {
    const user = userEvent.setup();

    renderMainLayout({
      initialEntries: ["/chat?temp=true"],
      children: <SaveActionRegistrant disabled />,
    });

    const saveButtons = await screen.findAllByTitle("chat.actions.saveToChat");
    expect(saveButtons[0]).toBeDisabled();
    await user.click(saveButtons[0]);

    expect(screen.queryByText("chat.actions.saveToChatConfirmTitle")).not.toBeInTheDocument();
  });

  it("preserves model and workflow query params when opening a temporary chat", async () => {
    const workflowId = "wf_1VgEh72lXvTXkT";

    renderMainLayout({
      initialEntries: [`/chat?model=model-a&workflow=${workflowId}`],
      children: <LocationProbe />,
    });

    await waitFor(() => {
      expect(getNavigationItem("chat.actions.newTempChat")?.onClick).toBeTypeOf("function");
    });

    act(() => {
      getNavigationItem("chat.actions.newTempChat")?.onClick?.(createNavigationInteraction());
    });

    await waitFor(() => {
      expect(screen.getByTestId("location-probe")).toHaveTextContent(
        `/chat?model=model-a&temp=true&workflow=${workflowId}`,
      );
    });
  });

  it("resets an already open temp chat immediately when there is no save action", async () => {
    renderMainLayout({ initialEntries: ["/chat?temp=true"] });

    await waitFor(() => {
      expect(getNavigationItem("chat.actions.newTempChat")?.onClick).toBeTypeOf("function");
    });

    act(() => {
      getNavigationItem("chat.actions.newTempChat")?.onClick?.(createNavigationInteraction());
    });

    expect(mockRegisteredResetHandler).not.toHaveBeenCalled();
  });

  it("asks before resetting the current temp chat when a save action is visible", async () => {
    renderMainLayout({
      initialEntries: ["/chat?temp=true"],
      children: <SaveActionRegistrant />,
    });

    await waitFor(() => {
      expect(getNavigationItem("chat.actions.newTempChat")?.onClick).toBeTypeOf("function");
    });

    act(() => {
      getNavigationItem("chat.actions.newTempChat")?.onClick?.(createNavigationInteraction());
    });

    expect(screen.getByText("chat.actions.resetTempChatConfirmTitle")).toBeInTheDocument();
  });

  it("resets temp chat before unguarded navigation to New Chat", async () => {
    renderMainLayout({
      initialEntries: ["/chat?temp=true"],
      children: (
        <>
          <ResetRegistrant />
          <LocationProbe />
        </>
      ),
    });

    await waitFor(() => {
      expect(getNavigationItem("chat.actions.newChat")?.onClick).toBeTypeOf("function");
    });

    act(() => {
      getNavigationItem("chat.actions.newChat")?.onClick?.(createNavigationInteraction());
    });

    await waitFor(() => {
      expect(screen.getByTestId("location-probe")).toHaveTextContent("/chat");
    });
    expect(mockRegisteredResetHandler).toHaveBeenCalledTimes(1);
  });

  it("asks before leaving a temp chat with messages and blocks reset on cancel", async () => {
    const user = userEvent.setup();

    renderMainLayout({
      initialEntries: ["/chat?temp=true"],
      children: <SaveActionRegistrant />,
    });

    await waitFor(() => {
      expect(getNavigationItem("chat.actions.newChat")?.onClick).toBeTypeOf("function");
    });

    act(() => {
      getNavigationItem("chat.actions.newChat")?.onClick?.(createNavigationInteraction());
    });

    expect(screen.getByText("chat.actions.resetTempChatConfirmTitle")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "common.actions.cancel" }));

    expect(mockRegisteredResetHandler).not.toHaveBeenCalled();
  });

  it("hides the save-to-chat button entirely when no save action is registered", async () => {
    renderMainLayout({ initialEntries: ["/chat?temp=true"] });

    // No SaveActionRegistrant — isVisible defaults to false → button not rendered
    await waitFor(() => {
      expect(screen.queryByTitle("chat.actions.saveToChat")).not.toBeInTheDocument();
    });
  });

  it("does not invoke save action when confirming while disabled", async () => {
    const user = userEvent.setup();
    const onSave = vi.fn();

    renderMainLayout({
      initialEntries: ["/chat?temp=true"],
      children: <SaveActionRegistrant disabled onSave={onSave} />,
    });

    // Button is rendered but disabled — clicking should not open dialog
    const saveButton = await screen.findAllByTitle("chat.actions.saveToChat");
    expect(saveButton[0]).toBeDisabled();
    await user.click(saveButton[0]);

    expect(screen.queryByText("chat.actions.saveToChatConfirmTitle")).not.toBeInTheDocument();
    expect(onSave).not.toHaveBeenCalled();
  });

  it("resets temp chat after confirmation when leaving to another chat", async () => {
    const user = userEvent.setup();

    renderMainLayout({
      initialEntries: ["/chat?temp=true"],
      children: <SaveActionRegistrant />,
    });

    await waitFor(() => {
      expect(getNavigationItem("chat.actions.newChat")?.onClick).toBeTypeOf("function");
    });

    act(() => {
      getNavigationItem("chat.actions.newChat")?.onClick?.(createNavigationInteraction());
    });

    await user.click(screen.getByRole("button", { name: "chat.actions.resetTempChatConfirm" }));

    expect(mockRegisteredResetHandler).toHaveBeenCalledTimes(1);
  });

  it("closes the save dialog on successful save but keeps it open on failure", async () => {
    const user = userEvent.setup();
    let saveResolveValue: TempChatSaveResult = { status: "failed" };
    const onSave = vi.fn().mockImplementation(async () => saveResolveValue);

    renderMainLayout({
      initialEntries: ["/chat?temp=true"],
      children: <SaveActionRegistrant onSave={onSave} />,
    });

    // 1st attempt: Failure
    await user.click((await screen.findAllByTitle("chat.actions.saveToChat"))[0]);
    expect(screen.getByText("chat.actions.saveToChatConfirmTitle")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "chat.actions.saveToChatConfirm" }));
    expect(onSave).toHaveBeenCalledTimes(1);
    // Dialog should still be open
    expect(screen.getByText("chat.actions.saveToChatConfirmTitle")).toBeInTheDocument();

    // 2nd attempt: Success
    saveResolveValue = { status: "saved", sessionId: TEST_SESSION_ID };
    await user.click(screen.getByRole("button", { name: "chat.actions.saveToChatConfirm" }));
    expect(onSave).toHaveBeenCalledTimes(2);

    // Dialog should be closed
    await waitFor(() => {
      expect(screen.queryByText("chat.actions.saveToChatConfirmTitle")).not.toBeInTheDocument();
    });
  });
});

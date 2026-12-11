import { describe, expect, it } from "vitest";
import { ChatTreeBuilder, testMessageId } from "@/features/chat/test-utils";
import { getActiveBranchEntryId } from "../../selectors";
import { createEmptyTree } from "../fixtures";

describe("getActiveBranchEntryId", () => {
  it("returns null for an empty tree", () => {
    const tree = createEmptyTree();
    expect(getActiveBranchEntryId(tree, null)).toBeNull();
  });

  it("returns null for a plain branch with no edited/continuation metadata", () => {
    // m1 -> a1 -> m2 -> a2, no edits
    const tree = new ChatTreeBuilder()
      .addRoot({ id: "m1", role: "user" })
      .addChild("m1", { id: "a1", role: "assistant" })
      .addChild("a1", { id: "m2", role: "user" })
      .addChild("m2", { id: "a2", role: "assistant" })
      .build();

    expect(getActiveBranchEntryId(tree, testMessageId("a2"))).toBeNull();
  });

  it("stays null across a normal append to a plain branch", () => {
    const tree = new ChatTreeBuilder()
      .addRoot({ id: "m1", role: "user" })
      .addChild("m1", { id: "a1", role: "assistant" })
      .addChild("a1", { id: "m2", role: "user" })
      .build();

    expect(getActiveBranchEntryId(tree, testMessageId("m1"))).toBeNull();
    expect(getActiveBranchEntryId(tree, testMessageId("m2"))).toBeNull();
  });

  it("is unaffected by streaming content updates (identity, not content, drives the result)", () => {
    const tree = new ChatTreeBuilder()
      .addRoot({ id: "m1", role: "user" })
      .addChild("m1", { id: "a1", role: "assistant", isStreaming: true, text: "partial" })
      .build();

    expect(getActiveBranchEntryId(tree, testMessageId("a1"))).toBeNull();
  });

  it("returns the edited message id when the active leaf is a sibling branch created by editing", () => {
    // m1 -> a1 -> m2 -> a2
    //                └-> edited-m2 (edited_source_message_id: m2) -> edited-a2
    const tree = new ChatTreeBuilder()
      .addRoot({ id: "m1", role: "user" })
      .addChild("m1", { id: "a1", role: "assistant" })
      .addChild("a1", { id: "m2", role: "user" })
      .addChild("m2", { id: "a2", role: "assistant" })
      .addChild("a1", {
        id: "edited-m2",
        role: "user",
        edited_source_message_id: testMessageId("m2"),
      })
      .addChild("edited-m2", { id: "edited-a2", role: "assistant" })
      .build();

    expect(getActiveBranchEntryId(tree, testMessageId("edited-a2"))).toBe(testMessageId("edited-m2"));
    // The sibling (un-edited) branch must still resolve to null.
    expect(getActiveBranchEntryId(tree, testMessageId("a2"))).toBeNull();
  });

  it("keeps the same branchEntryId when a normal message is appended after an edited branch", () => {
    // m1 -> a1 -> edited-m2 -> edited-a2 -> m3 -> a3
    const tree = new ChatTreeBuilder()
      .addRoot({ id: "m1", role: "user" })
      .addChild("m1", { id: "a1", role: "assistant" })
      .addChild("a1", {
        id: "edited-m2",
        role: "user",
        edited_source_message_id: testMessageId("m2"),
      })
      .addChild("edited-m2", { id: "edited-a2", role: "assistant" })
      .addChild("edited-a2", { id: "m3", role: "user" })
      .addChild("m3", { id: "a3", role: "assistant" })
      .build();

    expect(getActiveBranchEntryId(tree, testMessageId("a3"))).toBe(testMessageId("edited-m2"));
  });

  it("switches to the newer entry id when a branch is edited again (re-edit)", () => {
    // m2
    // ├-> edited-m2 (edited_source_message_id: m2)
    // └-> edited-m2-v2 (edited_source_message_id: m2)
    const tree = new ChatTreeBuilder()
      .addRoot({ id: "m1", role: "user" })
      .addChild("m1", { id: "a1", role: "assistant" })
      .addChild("a1", { id: "m2", role: "user" })
      .addChild("m2", { id: "a2", role: "assistant" })
      .addChild("a1", {
        id: "edited-m2",
        role: "user",
        edited_source_message_id: testMessageId("m2"),
      })
      .addChild("edited-m2", { id: "edited-a2", role: "assistant" })
      .addChild("a1", {
        id: "edited-m2-v2",
        role: "user",
        edited_source_message_id: testMessageId("m2"),
      })
      .build();

    expect(getActiveBranchEntryId(tree, testMessageId("edited-m2-v2"))).toBe(testMessageId("edited-m2-v2"));
    expect(getActiveBranchEntryId(tree, testMessageId("edited-a2"))).toBe(testMessageId("edited-m2"));
  });

  it("returns the continuation message id for a continued assistant branch", () => {
    const tree = new ChatTreeBuilder()
      .addRoot({ id: "m1", role: "user" })
      .addChild("m1", {
        id: "continued-a1",
        role: "assistant",
        continuation_source_message_id: testMessageId("a1-source"),
      })
      .build();

    expect(getActiveBranchEntryId(tree, testMessageId("continued-a1"))).toBe(testMessageId("continued-a1"));
  });

  it("is unchanged when the same tree is rebuilt as a new object (reload)", () => {
    const build = () =>
      new ChatTreeBuilder()
        .addRoot({ id: "m1", role: "user" })
        .addChild("m1", {
          id: "edited-m2",
          role: "user",
          edited_source_message_id: testMessageId("m2"),
        })
        .build();

    const first = getActiveBranchEntryId(build(), testMessageId("edited-m2"));
    const second = getActiveBranchEntryId(build(), testMessageId("edited-m2"));
    expect(first).toBe(second);
    expect(first).toBe(testMessageId("edited-m2"));
  });

  it("returns null when activeMessageId is null", () => {
    const tree = new ChatTreeBuilder().addRoot({ id: "m1", role: "user" }).build();
    expect(getActiveBranchEntryId(tree, null)).toBeNull();
  });

  it("returns null when activeMessageId does not exist in the tree", () => {
    const tree = new ChatTreeBuilder().addRoot({ id: "m1", role: "user" }).build();
    expect(getActiveBranchEntryId(tree, testMessageId("missing"))).toBeNull();
  });
});

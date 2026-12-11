import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { afterEach, describe, expect, it } from "vitest";
import { runCheck } from "./check-frontend-contract-duplicates";

const temporaryDirectories: string[] = [];

const createProject = (source: string, fileName = "source.ts") => {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), "frontend-contract-duplicates-"));
  const sourceRoot = path.join(root, "frontend", "src");
  fs.mkdirSync(sourceRoot, { recursive: true });
  fs.mkdirSync(path.join(sourceRoot, "types", "api"), { recursive: true });
  fs.mkdirSync(path.join(sourceRoot, "types", "workflow"), { recursive: true });
  fs.writeFileSync(
    path.join(sourceRoot, "types", "api", "contracts.gen.ts"),
    `
export const MESSAGE_ROLE = {
  USER: "user",
  ASSISTANT: "assistant",
  SYSTEM: "system",
} as const satisfies Record<string, import("./types.gen").MessageRole>;
export type MessageRole = (typeof MESSAGE_ROLE)[keyof typeof MESSAGE_ROLE];

export const AUTH_STATUS = {
  AUTHENTICATED: "authenticated",
  EXPIRED: "expired",
  UNAUTHENTICATED: "unauthenticated",
} as const satisfies Record<string, string>;
export type AuthStatus = (typeof AUTH_STATUS)[keyof typeof AUTH_STATUS];

export const USER_ROLE = {
  USER: "user",
  ADMIN: "admin",
} as const satisfies Record<string, import("./types.gen").UserRole>;
export type UserRole = (typeof USER_ROLE)[keyof typeof USER_ROLE];

export const CROSS_TAB_EVENT_TYPE = {
  AUTH_LOGIN: "auth.login",
  AUTH_LOGOUT: "auth.logout",
  AUTH_REFRESHED: "auth.refreshed",
  CHAT_SESSION_CHANGED: "chat.session.changed",
  CHAT_SESSION_DELETED: "chat.session.deleted",
  CHAT_SESSION_GENERATION_STATE: "chat.session.generation-state",
  SETTINGS_CHANGED: "settings.changed",
} as const satisfies Record<string, string>;
export type CrossTabEventType = (typeof CROSS_TAB_EVENT_TYPE)[keyof typeof CROSS_TAB_EVENT_TYPE];

export const CHAT_SESSION_CHANGED_MUTATION = {
  IMPORTED: "imported",
  MESSAGE_DELETED: "message-deleted",
  SAVED: "saved",
  TITLE_UPDATED: "title-updated",
} as const satisfies Record<string, string>;
export type ChatSessionChangedMutation = (typeof CHAT_SESSION_CHANGED_MUTATION)[keyof typeof CHAT_SESSION_CHANGED_MUTATION];

export const CHAT_SESSION_GENERATION_PHASE = {
  STARTED: "started",
  HEARTBEAT: "heartbeat",
  ENDED: "ended",
} as const satisfies Record<string, string>;
export type ChatSessionGenerationPhase = (typeof CHAT_SESSION_GENERATION_PHASE)[keyof typeof CHAT_SESSION_GENERATION_PHASE];
`,
    "utf8",
  );
  fs.writeFileSync(
    path.join(sourceRoot, "types", "workflow", "contracts.gen.ts"),
    `
export const INTERACTION_KIND = {
  ACTION: "action",
  DISPLAY: "display",
  CONFIRMATION: "confirmation",
  SELECTION: "selection",
  INPUT: "input",
} as const satisfies Record<string, import("./types.gen").InteractionKind>;
export type InteractionKind = (typeof INTERACTION_KIND)[keyof typeof INTERACTION_KIND];

export const INTERACTION_COMPONENT = {
  BUTTON: "button",
  BUTTON_GROUP: "button_group",
  NOTICE: "notice",
  TEXT_INPUT: "text_input",
} as const satisfies Record<string, import("./types.gen").InteractionComponent>;
export type InteractionComponent = (typeof INTERACTION_COMPONENT)[keyof typeof INTERACTION_COMPONENT];

export const WORKFLOW_UI_ACTION_EVENT_KIND = {
  ACTION_CLICKED: "action_clicked",
} as const satisfies Record<string, import("./types.gen").WorkflowUiActionEventKind>;
export type WorkflowUiActionEventKind = (typeof WORKFLOW_UI_ACTION_EVENT_KIND)[keyof typeof WORKFLOW_UI_ACTION_EVENT_KIND];
`,
    "utf8",
  );
  fs.writeFileSync(path.join(sourceRoot, fileName), source, "utf8");
  temporaryDirectories.push(root);
  return root;
};

describe("check-frontend-contract-duplicates", () => {
  afterEach(() => {
    for (const directory of temporaryDirectories) fs.rmSync(directory, { recursive: true, force: true });
    temporaryDirectories.length = 0;
  });

  it.each([
    'type Role = "user" | "assistant" | "system";',
    'const roles = ["user", "assistant", "system"];',
    'const roles = new Set(["user", "assistant", "system"]);',
    'const valid = role === "user" || role === "assistant" || role === "system";',
  ])("rejects a duplicated persisted role contract", (source) => {
    expect(runCheck(createProject(source))).toHaveLength(1);
  });

  it("allows generated contract imports and authoring-mode collections", () => {
    const root = createProject(`
import { MESSAGE_ROLE_VALUES } from "@/types/api/contracts.gen";
const roles = MESSAGE_ROLE_VALUES;
const modes = ["user", "user_no_generation", "assistant", "system"];
void roles;
void modes;
`);
    expect(runCheck(root)).toHaveLength(0);
  });

  it("rejects closed contract type imports from generated schema types", () => {
    const root = createProject(`
import type { MessageRole, ChatPortableDocument } from "@/types/api/types.gen";
const role: MessageRole = "user";
void role;
`);
    expect(runCheck(root)).toHaveLength(1);
  });

  it("allows reasoned closed contract type import exceptions", () => {
    const root = createProject(`
import type { MessageRole } from "@/types/api/types.gen"; // contract-type-import-ok: schema compatibility probe
const role: MessageRole = "user";
void role;
`);
    expect(runCheck(root)).toHaveLength(0);
  });

  it.each([
    'type AuthStatus = "authenticated" | "expired" | "unauthenticated";',
    'const authStatuses = ["authenticated", "expired", "unauthenticated"];',
    'const valid = status === "authenticated" || status === "expired" || status === "unauthenticated";',
  ])("rejects duplicated AuthStatus contract values", (source) => {
    expect(runCheck(createProject(source))).toHaveLength(1);
  });

  it("allows generated AuthStatus imports and component-local UI state unions", () => {
    const root = createProject(`
import { AUTH_STATUS } from "@/types/api/contracts.gen";
type DialogMode = "create" | "edit" | "delete";
const current = AUTH_STATUS.authenticated;
void current;
`);
    expect(runCheck(root)).toHaveLength(0);
  });

  it.each([
    'type UserRole = "user" | "admin";',
    'const roles = ["user", "admin"];',
    'const roles = new Set(["user", "admin"]);',
    'const valid = role === "user" || role === "admin";',
  ])("rejects duplicated UserRole contract values", (source) => {
    expect(runCheck(createProject(source))).toHaveLength(1);
  });

  it("allows generated UserRole imports", () => {
    const root = createProject(`
import { USER_ROLE_VALUES } from "@/types/api/contracts.gen";
const roles = USER_ROLE_VALUES;
void roles;
`);
    expect(runCheck(root)).toHaveLength(0);
  });

  it.each([
    'type CrossTabEventType = "auth.login" | "auth.logout" | "auth.refreshed" | "chat.session.changed" | "chat.session.deleted" | "chat.session.generation-state" | "settings.changed";',
    'const types = ["auth.login", "auth.logout", "auth.refreshed", "chat.session.changed", "chat.session.deleted", "chat.session.generation-state", "settings.changed"];',
    'const types = new Set(["auth.login", "auth.logout", "auth.refreshed", "chat.session.changed", "chat.session.deleted", "chat.session.generation-state", "settings.changed"]);',
  ])("rejects duplicated CrossTabEventType contract values", (source) => {
    expect(runCheck(createProject(source))).toHaveLength(1);
  });

  it.each([
    'type ChatSessionChangedMutation = "imported" | "message-deleted" | "saved" | "title-updated";',
    'const mutations = ["imported", "message-deleted", "saved", "title-updated"];',
  ])("rejects duplicated ChatSessionChangedMutation contract values", (source) => {
    expect(runCheck(createProject(source))).toHaveLength(1);
  });

  it.each([
    'type ChatSessionGenerationPhase = "started" | "heartbeat" | "ended";',
    'const phases = ["started", "heartbeat", "ended"];',
    'const phases = new Set(["started", "heartbeat", "ended"]);',
  ])("rejects duplicated ChatSessionGenerationPhase contract values", (source) => {
    expect(runCheck(createProject(source))).toHaveLength(1);
  });

  it("allows generated CrossTabEventType and ChatSessionChangedMutation imports", () => {
    const root = createProject(`
import { CHAT_SESSION_CHANGED_MUTATION, CROSS_TAB_EVENT_TYPE } from "@/types/api/contracts.gen";
const current = CROSS_TAB_EVENT_TYPE.AUTH_LOGIN;
const mutation = CHAT_SESSION_CHANGED_MUTATION.SAVED;
void current;
void mutation;
`);
    expect(runCheck(root)).toHaveLength(0);
  });

  it("ignores generated and test files", () => {
    expect(runCheck(createProject('type Role = "user" | "assistant" | "system";', "types.gen.ts"))).toHaveLength(0);
  });

  it.each([
    "const enabled = preference.client_image_resize_effective ?? true;",
    "const limit = preference.message_text_max_bytes ?? 1048576;",
    "const priority = workflow.execution_priority ?? 100;",
    "const active = provider.is_active ?? true;",
    "const timeout = provider.timeout ?? 30;",
    "const when = event.when ?? true;",
    "const event = { id: 'main', trigger: 'trigger.chat.workflow_ui_action', when: true, steps: [] };",
  ])("rejects duplicated generated contract defaults", (source) => {
    expect(runCheck(createProject(source))).toHaveLength(1);
  });

  it("rejects each duplicated provider default in a provider object", () => {
    const root = createProject(
      "const providerForm = { provider_type: 'openai_compatible', base_url: '', timeout: 30, is_active: true };",
    );
    expect(runCheck(root)).toHaveLength(2);
  });

  it("rejects duplicated model selector default objects", () => {
    const root = createProject(`
const fallbackModelSelector = {
  grouping_mode: "none",
  pin_favorite_models_first: false,
};
void fallbackModelSelector;
`);
    expect(runCheck(root)).toHaveLength(2);
  });

  it.each(['const mode = settings.grouping_mode ?? "none";'])(
    "rejects duplicated model selector nullish fallback defaults",
    (source) => {
      expect(runCheck(createProject(source))).toHaveLength(1);
    },
  );

  it("allows generated model selector defaults", () => {
    const root = createProject(`
import { USER_SETTING_DEFAULTS } from "@/types/api/contracts.gen";
const mode = settings.grouping_mode ?? USER_SETTING_DEFAULTS.chat_model_view.grouping_mode;
void mode;
`);
    expect(runCheck(root)).toHaveLength(0);
  });

  it("allows line-level contract default exceptions", () => {
    const root = createProject("const timeout = provider.timeout ?? 30; // contract-default-ok: legacy fixture");
    expect(runCheck(root)).toHaveLength(0);
  });

  it("requires contract default exceptions to include a reason", () => {
    const root = createProject("const timeout = provider.timeout ?? 30; // contract-default-ok:");
    expect(runCheck(root)).toHaveLength(1);
  });

  it("does not treat logical-or display fallbacks as contract defaults", () => {
    const root = createProject('const label = provider.name || "Untitled";');
    expect(runCheck(root)).toHaveLength(0);
  });

  it("does not flag generic property names without provider or workflow event context", () => {
    const root = createProject(`
const enabled = options.enabled ?? true;
const timeout = request.timeout ?? 30;
const fields = { enabled: true, timeout: 30 };
`);
    expect(runCheck(root)).toHaveLength(0);
  });

  it.each([
    'const endpoint = "/api/media/pending/deletions";',
    'const contentEndpoint = "/api/media/assets/{media_asset_id}/content";',
    'const url = "/api/chat/completions";',
  ])("rejects duplicated API route path literals", (source) => {
    expect(runCheck(createProject(source))).toHaveLength(1);
  });

  it("rejects pending delete limit constants that duplicate generated contracts", () => {
    const root = createProject("const pendingDeleteKeyLimit = 100;");
    expect(runCheck(root)).toHaveLength(1);
  });

  it.each([
    'const interaction = { interaction_kind: "selection" };',
    'const interaction = { component: "button_group" };',
    'const interaction = { component: "text_input" };',
    'const event = { event_kind: "action_clicked" };',
    'const selected = interaction.interaction_kind === "selection";',
    'const selected = interaction.component === "button_group";',
    'const clicked = interaction.event_kind === "action_clicked";',
  ])("rejects duplicated workflow generated contract literals", (source) => {
    expect(runCheck(createProject(source))).toHaveLength(1);
  });

  it("does not flag workflow values without generated contract context", () => {
    const root = createProject(`
const label = "selection";
const icon = "button_group";
const event = "action_clicked";
void label;
void icon;
void event;
`);
    expect(runCheck(root)).toHaveLength(0);
  });

  it("allows unrelated numeric literals that happen to equal a generated limit", () => {
    const root = createProject("const progressPercent = 100;");
    expect(runCheck(root)).toHaveLength(0);
  });

  it("allows line-level duplicate exceptions for frontend-owned transport gaps", () => {
    const root = createProject(
      'const url = "/api/custom"; // contract-duplicate-ok: generated SDK cannot express this transport',
    );
    expect(runCheck(root)).toHaveLength(0);
  });

  it("requires duplicate exceptions to include a reason", () => {
    const root = createProject('const url = "/api/custom"; // contract-duplicate-ok:');
    expect(runCheck(root)).toHaveLength(1);
  });
});

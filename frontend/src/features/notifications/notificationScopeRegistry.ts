import type { ChatNotificationScope } from "@/types/notifications";

export type ScopeLifecycle = "session" | "temporary";

interface ScopeEntry {
  lifecycle: ScopeLifecycle;
  state: "active" | "deactivated" | "aliased" | "retired";
  alias?: ChatNotificationScope;
}

export const notificationScopeKey = (scope: ChatNotificationScope): string => String(scope);

/** Synchronous, process-local scope state. It intentionally has no persistence or cross-tab behavior. */
export class NotificationScopeRegistry {
  private readonly entries = new Map<string, ScopeEntry>();

  activate(scope: ChatNotificationScope, lifecycle: ScopeLifecycle): void {
    const key = notificationScopeKey(scope);
    const current = this.entries.get(key);
    if (current?.state === "retired" || (current?.state === "deactivated" && current.lifecycle === "temporary")) {
      return;
    }
    this.entries.set(key, { lifecycle, state: "active" });
  }

  deactivate(scope: ChatNotificationScope): boolean {
    const key = notificationScopeKey(scope);
    const current = this.entries.get(key);
    if (!current || current.state === "deactivated" || current.state === "retired") return false;
    if (current.state === "aliased") {
      this.entries.set(key, { ...current, state: "retired" });
      return false;
    }
    if (current.lifecycle === "session") {
      this.entries.set(key, { ...current, state: "deactivated" });
      for (const [aliasKey, entry] of this.entries) {
        if (entry.state === "aliased" && entry.alias === scope) {
          this.entries.set(aliasKey, { ...entry, state: "retired" });
        }
      }
      return false;
    }
    this.entries.set(key, { ...current, state: "deactivated" });
    return true;
  }

  promote(from: ChatNotificationScope, to: ChatNotificationScope): boolean {
    const current = this.entries.get(notificationScopeKey(from));
    if (current?.state === "aliased" && current.alias === to) return true;
    if (current?.state !== "active" || current.lifecycle !== "temporary") return false;
    this.entries.set(notificationScopeKey(from), { ...current, state: "aliased", alias: to });
    this.activate(to, "session");
    return true;
  }

  resolve(scope: ChatNotificationScope): ChatNotificationScope | undefined {
    const current = this.entries.get(notificationScopeKey(scope));
    if (!current) return scope;
    if (current.state === "deactivated" || current.state === "retired") return undefined;
    if (current.state === "aliased" && current.alias) return this.resolve(current.alias);
    return scope;
  }
}

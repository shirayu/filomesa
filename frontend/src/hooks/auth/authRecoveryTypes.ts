export type AuthRecoveryResult =
  | { readonly status: "recovered" }
  | { readonly status: "auth-required" }
  | { readonly status: "transient-failed"; readonly error: unknown }
  | { readonly status: "cache-missing" }
  | { readonly status: "stale" };

import { ROUTES } from "@/constants/routes.gen";

export interface LoginOptions {
  redirect?: boolean;
  redirectTo?: string;
}

/**
 * A redirectTo target must be an internal pathname (plus optional search/hash) so
 * that a crafted login redirect cannot send the user to an attacker-controlled origin.
 */
export const isSafeInternalRedirect = (redirectTo: string | undefined): redirectTo is string => {
  if (!redirectTo) {
    return false;
  }
  if (!redirectTo.startsWith("/") || redirectTo.startsWith("//")) {
    return false;
  }
  if (
    redirectTo === ROUTES.LOGIN ||
    redirectTo.startsWith(`${ROUTES.LOGIN}?`) ||
    redirectTo.startsWith(`${ROUTES.LOGIN}#`)
  ) {
    return false;
  }

  let parsed: URL;
  try {
    parsed = new URL(redirectTo, "http://internal.invalid");
  } catch {
    return false;
  }
  if (parsed.origin !== "http://internal.invalid") {
    return false;
  }

  return true;
};

export const resolveLoginRedirectTarget = (options: LoginOptions): string =>
  isSafeInternalRedirect(options.redirectTo) ? options.redirectTo : ROUTES.ROOT;

import { type CookieName, type CookieValue, parseCookieName, trustedCookieValue } from "@/types/semantic-types.gen";

export type { CookieName, CookieValue } from "@/types/semantic-types.gen";

// The server owns the CSRF cookie name: it carries a `__Secure-` prefix only when the deployment issues `Secure`
// cookies. GET /auth/csrf reports the name, so it stays unknown until the first preparation on this page.
let csrfCookieName: CookieName | null = null;

export const rememberCsrfCookieName = (name: string): void => {
  csrfCookieName = parseCookieName(name);
};

export const forgetCsrfCookieNameForTesting = (): void => {
  csrfCookieName = null;
};

const getCookieValue = (name: CookieName): CookieValue | null => {
  if (typeof document === "undefined") {
    return null;
  }

  const prefix = `${name}=`;
  const cookie = document.cookie
    .split(";")
    .map((part) => part.trim())
    .find((part) => part.startsWith(prefix));

  return cookie ? trustedCookieValue(decodeURIComponent(cookie.slice(prefix.length))) : null;
};

/** The current CSRF token, or null while the cookie name is unknown or the cookie is missing. */
export const readCsrfCookieValue = (): CookieValue | null =>
  csrfCookieName === null ? null : getCookieValue(csrfCookieName);

import { useCallback, useEffect, useRef } from "react";
import { type URLSearchParamsInit, useLocation, useSearchParams } from "react-router";

type SetURLSearchParams = ReturnType<typeof useSearchParams>[1];

/**
 * Drop-in replacement for react-router's useSearchParams whose setter becomes
 * a no-op after unmount or after the browser leaves its owning pathname.
 *
 * useNavigate()/useSearchParams() resolve relative navigation targets against
 * the calling component's own route. Because AppRoutes renders lazy-loaded
 * route components under a single <Suspense> boundary, a component can still
 * be mounted (and its effects still running) while React is transitioning to
 * a different route's lazy chunk. If an in-flight async resolution (a query
 * settling, a debounced update, a timeout) calls the setter during that
 * window, it pushes/replaces the URL relative to the *old* route and clobbers
 * whatever route the user already navigated to. Route-scoped URL-sync effects
 * must always go through this hook instead of react-router's useSearchParams
 * directly.
 *
 * This guards the setter itself (callable from anywhere: click handlers,
 * unrelated effects, query callbacks) rather than one effect's async result.
 * A mounted ref rejects calls after unmount, and the pathname check rejects
 * calls from an old route that remains mounted during a lazy-route transition.
 * See check-mounted-ref-reset for the lint that keeps the mounted ref from
 * getting stuck at false under StrictMode.
 */
export const useSafeSearchParams = (defaultInit?: URLSearchParamsInit) => {
  const [searchParams, setSearchParams] = useSearchParams(defaultInit);
  const location = useLocation();
  const isMountedRef = useRef(true);
  // BrowserRouter keeps the router location in sync with the browser URL.
  // MemoryRouter intentionally does not, so only apply the browser-path guard
  // when both locations agreed when this hook was created.
  const isBrowserLocationRef = useRef(window.location.pathname === location.pathname);
  // Reset synchronously on every render (not just in the mount effect) so that
  // React StrictMode's mount -> unmount -> remount probe (which reuses this
  // ref across the cycle) can't leave isMountedRef stuck at false forever.
  isMountedRef.current = true;

  useEffect(() => {
    return () => {
      isMountedRef.current = false;
    };
  }, []);

  const safeSetSearchParams = useCallback<SetURLSearchParams>(
    (nextInit, navigateOptions) => {
      // A route can remain mounted while React Router suspends the next lazy
      // route. In that window the old route's pending URL sync must not write
      // search params against the newly navigated pathname.
      if (!isMountedRef.current || (isBrowserLocationRef.current && window.location.pathname !== location.pathname)) {
        return;
      }
      setSearchParams(nextInit, navigateOptions);
    },
    [location.pathname, setSearchParams],
  );

  return [searchParams, safeSetSearchParams] as const;
};

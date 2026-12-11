import { useLocation } from "react-router";
import { ROUTES } from "@/constants/routes.gen";
import { CHAT_STATE_PARAMS } from "@/lib/chatUrl";

const ACTIVE_ROOT_ROUTES = [ROUTES.MODELS_ROOT, ROUTES.SETTINGS_ROOT, ROUTES.ADMIN_ROOT];

const normalizeSearch = (search: string | undefined, ignoredParams: readonly string[] = []) => {
  if (!search) {
    return "";
  }

  const cleaned = search.startsWith("?") ? search.slice(1) : search;
  if (!cleaned) {
    return "";
  }

  const params = new URLSearchParams(cleaned);
  const ignored = new Set(ignoredParams);
  const sortedEntries = Array.from(params.entries())
    .filter(([key]) => !ignored.has(key))
    .sort(([aKey, aValue], [bKey, bValue]) => {
      if (aKey === bKey) {
        return aValue.localeCompare(bValue);
      }
      return aKey.localeCompare(bKey);
    });

  return sortedEntries.map(([key, value]) => `${key}=${value}`).join("&");
};

const matchesActiveRoot = (targetPath: string, pathname: string) => {
  const matchesNestedRoot = ACTIVE_ROOT_ROUTES.some(
    (route) => targetPath === route && pathname.startsWith(`${route}/`),
  );
  const matchesModelsRoot = targetPath === ROUTES.MODELS_ROOT && pathname === ROUTES.MODELS_ROOT;
  return matchesNestedRoot || matchesModelsRoot;
};

const isChatRoute = (pathname: string) => pathname === ROUTES.CHAT || pathname.startsWith(`${ROUTES.CHAT}/`);

const splitHref = (href: string) => {
  const [targetWithoutHash, targetHash] = href.split("#", 2);
  const [targetPath, targetSearch] = targetWithoutHash.split("?");
  return { targetHash: targetHash ? `#${targetHash}` : "", targetPath, targetSearch };
};

export const useNavigationActive = () => {
  const location = useLocation();

  const isActive = (href: string, { ignoreFragment = false }: { ignoreFragment?: boolean } = {}) => {
    if (!href) {
      return false;
    }

    const { targetPath, targetSearch, targetHash } = splitHref(href);
    if (!ignoreFragment && (location.hash ?? "") !== targetHash) {
      return false;
    }

    if (matchesActiveRoot(targetPath, location.pathname)) {
      return normalizeSearch(targetSearch) === "";
    }

    if (location.pathname !== targetPath) {
      return false;
    }

    const ignoredParams = isChatRoute(targetPath) ? CHAT_STATE_PARAMS : [];
    const normalizedTargetSearch = normalizeSearch(targetSearch, ignoredParams);
    const normalizedCurrentSearch = normalizeSearch(location.search, ignoredParams);

    return normalizedTargetSearch === normalizedCurrentSearch;
  };

  return { isActive };
};

export interface SetupClaim {
  readonly generation: number;
  readonly token: string;
}

const CLAIM_FRAGMENT_KEY = "code";

export const parseSetupClaimCode = (value: string, generationValue: string | null = null): SetupClaim | null => {
  const decoded = value.trim();
  const separator = decoded.indexOf(":") >= 0 ? ":" : ".";
  const separatorIndex = decoded.indexOf(separator);
  const generationText = separatorIndex > 0 ? decoded.slice(0, separatorIndex) : generationValue;
  const token = separatorIndex > 0 ? decoded.slice(separatorIndex + 1) : decoded;
  const generation = Number(generationText);

  if (!Number.isSafeInteger(generation) || generation < 1 || token.length === 0) {
    return null;
  }
  return { generation, token };
};

/** Consume the one-shot claim before React can make its first request. */
export const consumeSetupClaimFromLocation = (): SetupClaim | null => {
  if (typeof window === "undefined" || window.location.hash.length === 0) {
    return null;
  }

  const fragment = new URLSearchParams(window.location.hash.slice(1));
  const code = fragment.get(CLAIM_FRAGMENT_KEY);
  const claim = code === null ? null : parseSetupClaimCode(code, fragment.get("generation"));
  window.history.replaceState(null, document.title, `${window.location.pathname}${window.location.search}`);
  return claim;
};

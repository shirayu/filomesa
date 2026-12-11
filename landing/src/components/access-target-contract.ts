import { ACCESS_METHODS } from "./access-methods";

export function isHttpsAccessMethod(value: string): boolean {
  return ACCESS_METHODS.some((method) => method.value === value && method.scheme === "https");
}

export function isValidIpv4(value: string): boolean {
  const octets = value.split(".");
  return octets.length === 4 && octets.every((octet) => /^\d{1,3}$/.test(octet) && Number(octet) <= 255);
}

export function isValidPort(value: string, optional: boolean): boolean {
  const trimmed = value.trim();
  if (!trimmed) return optional;
  return /^[1-9]\d{0,4}$/.test(trimmed) && Number(trimmed) <= 65535;
}

export function parseHttpsOrigin(value: string): string {
  const trimmed = value.trim();
  const candidate = trimmed.includes("://") ? trimmed : `https://${trimmed}`;
  try {
    const url = new URL(candidate);
    const hasPath = url.pathname !== "/" && url.pathname !== "";
    if (url.protocol !== "https:" || url.username || url.password || hasPath || url.search || url.hash) return "";
    return url.origin;
  } catch {
    return "";
  }
}

export function getApiBaseUrl(): string {
  return import.meta.env.VITE_FILOMESA_API_URL || "";
}

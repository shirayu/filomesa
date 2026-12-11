export const ACCESS_METHODS = [
  {
    value: "local",
    scheme: "http",
    label: "This computer only",
    description: "Use HTTP from the computer running FiloMesa.",
    icon: "local",
    cleanupGuidance: "No external route is active. Nothing else needs to be turned off.",
  },
  {
    value: "tailnet",
    scheme: "https",
    label: "Private Tailnet with HTTPS",
    description: "Reach it over your Tailscale network using HTTPS.",
    icon: "tailnet",
    cleanupGuidance:
      "After the new method works, turn off the existing Tailscale Serve route if you no longer need it. Remove its old origin from system_config.cors.origins if it is no longer used. Keep Tailscale installed if other services use it.",
  },
  {
    value: "public",
    scheme: "https",
    label: "Public hostname with HTTPS",
    description: "Use a hostname served by your own HTTPS reverse proxy.",
    icon: "public",
    cleanupGuidance:
      "After the new method works, disable the old reverse-proxy route and any router port forwarding if they are no longer needed. Remove the old HTTPS origin from FiloMesa's CORS configuration.",
  },
] as const;

export type AccessMethod = (typeof ACCESS_METHODS)[number]["value"];

export const HOST_OS_OPTIONS = [
  { value: "linux", label: "Linux", icon: "linux" },
  { value: "windows", label: "Windows with WSL 2", icon: "windows" },
  { value: "macos", label: "macOS", icon: "apple" },
] as const;

export const CONTAINER_RUNTIME_OPTIONS = [
  { value: "docker", label: "Docker Compose", icon: "docker" },
  { value: "podman", label: "Podman Compose", icon: "podman" },
] as const;

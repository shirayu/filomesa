export type ContainerRuntimeValue = "docker" | "podman";

const COMPOSE_FILE = "containers/prod/compose.yaml";

export const TAILNET_SERVE_HTTPS_PORT = 8443;

// Podman runs `up` with plain progress output; the default live terminal rendering looked like an endless loop.
export function composeCommand(runtime: ContainerRuntimeValue, options: { plainProgress?: boolean } = {}): string {
  const progress = runtime === "podman" && options.plainProgress ? " --progress plain" : "";
  return `${runtime} compose${progress} -p filomesa -f ${COMPOSE_FILE}`;
}

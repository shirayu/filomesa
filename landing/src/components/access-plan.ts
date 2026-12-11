import { ACCESS_METHODS, type AccessMethod } from "./access-methods";
import { isHttpsAccessMethod, isValidIpv4, isValidPort, parseHttpsOrigin } from "./access-target-contract";
import { type ContainerRuntimeValue, composeCommand, TAILNET_SERVE_HTTPS_PORT } from "./compose";

export type AccessMethodValue = AccessMethod;

export interface AccessPlanInput {
  from: string;
  to: string;
  runtime: string;
  port: string;
  httpsUrl?: string;
  remoteProxyAddress?: string;
  remoteProxy?: boolean;
}

export interface AccessPlanStep {
  title: string;
  description: string;
}

export type AccessField = "selection" | "port" | "httpsUrl" | "remoteProxyAddress";

export interface AccessPlanIssue {
  field: AccessField;
  message: string;
}

export interface AccessPlan {
  errors: AccessPlanIssue[];
  steps: AccessPlanStep[];
  command: string;
  corsCommand: string;
  appRestartCommand: string;
  peerInstructions: string;
}

const TAILNET_HTTPS_URL_COMMAND = `tailscale status --json | python -m scripts.tools.tailscale_https_url --port ${TAILNET_SERVE_HTTPS_PORT}`;

function isAccessMethod(value: string): value is AccessMethodValue {
  return ACCESS_METHODS.some((method) => method.value === value);
}

function isContainerRuntime(value: string): value is ContainerRuntimeValue {
  return value === "docker" || value === "podman";
}

export function hasIssue(errors: readonly AccessPlanIssue[], field: AccessField): boolean {
  return errors.some((error) => error.field === field);
}

export function getHttpsUrlGuidance(to: string): { placeholder: string; help: string } {
  return to === "tailnet"
    ? {
        placeholder: "https://device.tailnet.ts.net:<port>",
        help: "The URL is generated from the host's Tailscale DNS name.",
      }
    : {
        placeholder: "https://chat.example.com",
        help: "Use the URL users open in the browser, including a non-default port and no path. Port 443 may be omitted.",
      };
}

function validateSelections(input: AccessPlanInput): AccessPlanIssue[] {
  const errors: AccessPlanIssue[] = [];
  if (!isAccessMethod(input.from) || !isAccessMethod(input.to) || input.from === input.to) {
    errors.push({ field: "selection", message: "Choose two different access methods." });
  }
  if (!isContainerRuntime(input.runtime))
    errors.push({ field: "selection", message: "Choose the container runtime used by this installation." });
  return errors;
}

function validateHttpsDetails(to: string, origin: string): AccessPlanIssue[] {
  const errors: AccessPlanIssue[] = [];
  if (to === "public" && !origin)
    errors.push({ field: "httpsUrl", message: "Enter the hostname users will open, with no path." });
  return errors;
}

function validateTargetDetails(input: AccessPlanInput): AccessPlanIssue[] {
  const errors: AccessPlanIssue[] = [];
  const to = input.to;
  const origin = parseHttpsOrigin(input.httpsUrl?.trim() ?? "");
  const remoteProxyAddress = input.remoteProxyAddress?.trim() ?? "";
  if (!isValidPort(input.port, false)) {
    errors.push({ field: "port", message: "Enter a port from 1 to 65535." });
  }
  errors.push(...validateHttpsDetails(to, origin));
  if (to === "public" && input.remoteProxy && !isValidIpv4(remoteProxyAddress)) {
    errors.push({
      field: "remoteProxyAddress",
      message: "Enter the FiloMesa host IPv4 address reachable from the proxy host.",
    });
  }
  return errors;
}

function getBindAddress(input: AccessPlanInput): string {
  if (input.to === "public" && input.remoteProxy) return input.remoteProxyAddress?.trim() ?? "";
  return "127.0.0.1";
}

function createApplyCommand(runtime: ContainerRuntimeValue, port: string, address: string): string {
  const env = [`FILOMESA_PROXY_PEER=""`, `FILOMESA_BIND_ADDRESS="${address}"`, `FILOMESA_PORT="${port}"`].join(" ");
  const compose = composeCommand(runtime, { plainProgress: true });
  return `${env} \\
  ${compose} up -d phase-gateway app`;
}

function shellQuote(value: string): string {
  return `'${value.replaceAll("'", "'\\''")}'`;
}

function createPeerCommand(
  runtime: ContainerRuntimeValue,
  port: string,
  address: string,
  origin: string,
  useTailnetUrl = false,
): string {
  const urlSetup = useTailnetUrl ? `FILOMESA_HTTPS_URL="$(${TAILNET_HTTPS_URL_COMMAND})" &&` : "";
  const urlArgument = useTailnetUrl ? '"$FILOMESA_HTTPS_URL"' : shellQuote(origin);
  return [
    urlSetup,
    "python -m scripts.tools.https_proxy_peer",
    `  --runtime ${runtime}`,
    `  --url ${urlArgument}`,
    `  --port ${port}`,
    `  --bind-address ${address}`,
  ]
    .filter(Boolean)
    .join(" \\\n");
}

function createCorsCommand(runtime: ContainerRuntimeValue, origin: string, useTailnetUrl = false): string {
  const urlSetup = useTailnetUrl ? `FILOMESA_HTTPS_URL="$(${TAILNET_HTTPS_URL_COMMAND})" &&` : "";
  const urlArgument = useTailnetUrl ? '"$FILOMESA_HTTPS_URL"' : shellQuote(origin);
  return [
    urlSetup,
    `${composeCommand(runtime)} run --rm --no-deps`,
    "  -e FILOMESA_DATABASE_URL_FILE=/run/filomesa-provisioning/database/provisioning/database-url",
    `  db-bootstrap filomesa db server-config add-origin ${urlArgument}`,
  ]
    .filter(Boolean)
    .join(" \\\n");
}

function createAppRestartCommand(runtime: ContainerRuntimeValue): string {
  return `${composeCommand(runtime)} restart app`;
}

const HTTPS_PEER_INSTRUCTIONS =
  "Run the host command below from the FiloMesa repository to identify the HTTPS proxy peer.";

function createHTTPSPreparationSteps(to: AccessMethodValue, port: string, address: string): AccessPlanStep[] {
  const routeSteps: AccessPlanStep[] =
    to === "tailnet"
      ? [
          {
            title: "Inspect existing Tailscale Serve routes",
            description: "On the FiloMesa host, run tailscale serve status before changing any routes.",
          },
          {
            title: "Start the FiloMesa Tailscale Serve route",
            description: `Configure the dedicated HTTPS port ${TAILNET_SERVE_HTTPS_PORT} to forward to host port ${port}.`,
          },
          {
            title: "Confirm the Tailscale Serve URL",
            description:
              "Run tailscale serve status and use the HTTPS URL it reports, including its port when present.",
          },
        ]
      : [
          {
            title: "Point DNS to the reverse proxy",
            description: "Configure the public hostname to resolve to the reverse proxy.",
          },
          {
            title: "Configure the HTTPS reverse proxy",
            description: `Forward HTTPS requests to ${address}:${port}, preserve Host, and forward X-Forwarded-Proto.`,
          },
        ];
  return [
    ...routeSteps,
    { title: "Identify the HTTPS proxy peer", description: HTTPS_PEER_INSTRUCTIONS },
    {
      title: "Open the one-time HTTPS URL",
      description: "Open the URL printed by the host command through the configured HTTPS route.",
    },
    {
      title: "Confirm the proxy peer",
      description: "When prompted in the host terminal, confirm the observed proxy peer.",
    },
  ];
}

function createHTTPPreparationSteps(): AccessPlanStep[] {
  return [
    {
      title: "Prepare local access",
      description: "No proxy or HTTPS settings are needed. The gateway will listen only on this computer.",
    },
  ];
}

function createDowngradeSteps(from: AccessMethodValue): AccessPlanStep[] {
  const stopDescription =
    from === "tailnet"
      ? "Stop the Tailscale Serve route on the FiloMesa host before changing the app to local HTTP."
      : "Disable the public reverse-proxy route and any router forwarding before changing the app to local HTTP.";
  return [
    { title: "Stop the current HTTPS route", description: stopDescription },
    {
      title: "Restore loopback proxy trust",
      description:
        "The generated command clears FILOMESA_PROXY_PEER so the gateway returns to its loopback-only default. Keep the old CORS origin until the new route has been verified.",
    },
  ];
}

function createCleanupSteps(from: AccessMethodValue, to: AccessMethodValue): AccessPlanStep[] {
  if (isHttpsAccessMethod(from) && !isHttpsAccessMethod(to)) {
    return [
      {
        title: "Remove obsolete HTTPS settings",
        description:
          "After the new route works, remove the old HTTPS origin from system_config.cors.origins and delete any proxy, firewall, or Tailscale Serve configuration you no longer need. For Tailscale Serve, inspect its status first and only disable a port when its current route is uniquely the FiloMesa route; otherwise leave the shared or uncertain configuration unchanged.",
      },
    ];
  }
  if (from === "local") return [];
  const modeFrom = ACCESS_METHODS.find((mode) => mode.value === from);
  return modeFrom ? [{ title: `Retire ${modeFrom.label}`, description: modeFrom.cleanupGuidance }] : [];
}

function createSteps(
  from: AccessMethodValue,
  to: AccessMethodValue,
  port: string,
  address: string,
  origin: string,
): AccessPlanStep[] {
  const isDowngrade = isHttpsAccessMethod(from) && !isHttpsAccessMethod(to);
  const preparation = isDowngrade
    ? createDowngradeSteps(from)
    : isHttpsAccessMethod(to)
      ? createHTTPSPreparationSteps(to, port, address)
      : createHTTPPreparationSteps();
  const applyDescription = isDowngrade
    ? `Recreate the gateway and app with the command below. It binds FiloMesa to ${address}:${port} and restores loopback-only proxy trust.`
    : isHttpsAccessMethod(to)
      ? `Run the Compose command printed by the peer-check command. It binds FiloMesa to ${address}:${port}. Keep access to the host terminal while applying the change.`
      : `Recreate the gateway and app with the command below. It binds FiloMesa to ${address}:${port}. Changing the bind address interrupts access through the previous address. Keep access to the host terminal while applying the change.`;
  const testAddress = to === "local" ? `http://localhost:${port}` : origin || "the Tailscale HTTPS URL";
  return [
    ...preparation,
    { title: "Apply the new access settings", description: applyDescription },
    ...(isHttpsAccessMethod(to)
      ? [
          {
            title: "Add this URL to CORS",
            description: `After setup has created the database, run the command below to add ${origin || "the Tailscale HTTPS URL"} while preserving existing origins.`,
          },
          {
            title: "Reload the app with the new origin",
            description: "Run the command below to restart the app so it loads the updated origin.",
          },
        ]
      : []),
    {
      title: "Open the new access route",
      description: `Open ${testAddress || "the new HTTPS URL"} in a browser.`,
    },
    { title: "Sign in", description: "Confirm you can sign in through the new route." },
    { title: "Verify session refresh", description: "Confirm you remain signed in after the session refreshes." },
    { title: "Upload a file", description: "Choose a file and start an upload." },
    { title: "Confirm the upload", description: "Confirm the upload completes." },
    ...createCleanupSteps(from, to),
  ];
}

export function buildAccessPlan(input: AccessPlanInput): AccessPlan {
  const errors = [...validateSelections(input), ...validateTargetDetails(input)];
  if (errors.length)
    return { errors, steps: [], command: "", corsCommand: "", appRestartCommand: "", peerInstructions: "" };

  const from = input.from as AccessMethodValue;
  const to = input.to as AccessMethodValue;
  const runtime = input.runtime as ContainerRuntimeValue;
  const port = input.port.trim();
  const address = getBindAddress(input);
  const origin = isHttpsAccessMethod(to) ? parseHttpsOrigin(input.httpsUrl?.trim() ?? "") : "";
  const usesHttps = isHttpsAccessMethod(to);
  const useTailnetUrl = to === "tailnet";
  const command = usesHttps
    ? createPeerCommand(runtime, port, address, origin, useTailnetUrl)
    : createApplyCommand(runtime, port, address);
  const corsCommand = usesHttps ? createCorsCommand(runtime, origin, useTailnetUrl) : "";
  const appRestartCommand = usesHttps ? createAppRestartCommand(runtime) : "";

  return {
    errors: [],
    steps: createSteps(from, to, port, address, origin),
    command,
    corsCommand,
    appRestartCommand,
    peerInstructions: usesHttps ? HTTPS_PEER_INSTRUCTIONS : "",
  };
}

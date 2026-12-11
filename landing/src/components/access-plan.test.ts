import { describe, expect, it } from "vitest";
import { buildAccessPlan, getHttpsUrlGuidance } from "./access-plan";

describe("buildAccessPlan", () => {
  it("does not generate HTTPS commands before a valid URL is provided", () => {
    const plan = buildAccessPlan({ from: "local", to: "public", runtime: "docker", port: "26100" });

    expect(plan.command).toBe("");
    expect(plan.corsCommand).toBe("");
    expect(plan.appRestartCommand).toBe("");
    expect(plan.peerInstructions).toBe("");
    expect(plan.errors.map((error) => error.message)).toContain("Enter the hostname users will open, with no path.");
  });

  it("generates the peer check and origin commands for a ported public URL", () => {
    const plan = buildAccessPlan({
      from: "local",
      to: "public",
      runtime: "docker",
      port: "26100",
      httpsUrl: "https://chat.example.com:9443",
    });

    expect(plan.peerInstructions).toContain("identify the HTTPS proxy peer");
    expect(plan.peerInstructions).toBe(
      plan.steps.find((step) => step.title === "Identify the HTTPS proxy peer")?.description,
    );
    expect(plan.steps.map((step) => step.title)).toEqual([
      "Point DNS to the reverse proxy",
      "Configure the HTTPS reverse proxy",
      "Identify the HTTPS proxy peer",
      "Open the one-time HTTPS URL",
      "Confirm the proxy peer",
      "Apply the new access settings",
      "Add this URL to CORS",
      "Reload the app with the new origin",
      "Open the new access route",
      "Sign in",
      "Verify session refresh",
      "Upload a file",
      "Confirm the upload",
    ]);
    expect(plan.command).toBe(
      "python -m scripts.tools.https_proxy_peer \\\n  --runtime docker \\\n  --url 'https://chat.example.com:9443' \\\n  --port 26100 \\\n  --bind-address 127.0.0.1",
    );
    expect(plan.corsCommand).toBe(
      "docker compose -p filomesa -f containers/prod/compose.yaml run --rm --no-deps \\\n  -e FILOMESA_DATABASE_URL_FILE=/run/filomesa-provisioning/database/provisioning/database-url \\\n  db-bootstrap filomesa db server-config add-origin 'https://chat.example.com:9443'",
    );
    expect(plan.appRestartCommand).toBe("docker compose -p filomesa -f containers/prod/compose.yaml restart app");
  });

  it("gets the Tailnet URL on the host for the generated commands", () => {
    const plan = buildAccessPlan({
      from: "local",
      to: "tailnet",
      runtime: "podman",
      port: "26100",
    });

    expect(plan.errors).toEqual([]);
    expect(plan.command).toContain(
      'FILOMESA_HTTPS_URL="$(tailscale status --json | python -m scripts.tools.tailscale_https_url --port 8443)"',
    );
    expect(plan.command).toContain('--url "$FILOMESA_HTTPS_URL"');
    expect(plan.corsCommand).toContain('add-origin "$FILOMESA_HTTPS_URL"');
    expect(plan.corsCommand).not.toContain("restart app");
    expect(plan.appRestartCommand).toBe("podman compose -p filomesa -f containers/prod/compose.yaml restart app");
  });

  it("does not generate commands for invalid HTTPS URLs", () => {
    for (const httpsUrl of ["http://chat.example.com", "chat.example.com/app", "https://user:pass@chat.example.com"]) {
      const plan = buildAccessPlan({ from: "local", to: "public", runtime: "docker", port: "26100", httpsUrl });
      expect(plan.command).toBe("");
      expect(plan.corsCommand).toBe("");
      expect(plan.appRestartCommand).toBe("");
      expect(plan.errors.map((error) => error.field)).toContain("httpsUrl");
    }
  });

  it("stops HTTPS before restoring loopback proxy trust when switching to local HTTP", () => {
    const plan = buildAccessPlan({ from: "tailnet", to: "local", runtime: "podman", port: "26100" });

    expect(plan.steps.map((step) => step.title)).toEqual([
      "Stop the current HTTPS route",
      "Restore loopback proxy trust",
      "Apply the new access settings",
      "Open the new access route",
      "Sign in",
      "Verify session refresh",
      "Upload a file",
      "Confirm the upload",
      "Remove obsolete HTTPS settings",
    ]);
    expect(plan.command).toContain('FILOMESA_PROXY_PEER=""');
    expect(plan.steps[0]?.description).toContain("before");
  });

  it("preserves remote proxy address validation", () => {
    const plan = buildAccessPlan({
      from: "local",
      to: "public",
      runtime: "docker",
      port: "26100",
      httpsUrl: "chat.example.com",
      remoteProxy: true,
      remoteProxyAddress: "invalid",
    });

    expect(plan.errors.map((error) => error.field)).toContain("remoteProxyAddress");
  });
});

describe("HTTPS URL input", () => {
  it("adds https:// when the scheme is omitted", () => {
    const plan = buildAccessPlan({
      from: "local",
      to: "public",
      runtime: "docker",
      port: "26100",
      httpsUrl: "chat.example.com",
    });
    expect(plan.errors).toEqual([]);
    expect(plan.command).toContain("--url 'https://chat.example.com'");
  });

  it("rejects http:// and paths", () => {
    expect(
      buildAccessPlan({
        from: "local",
        to: "public",
        runtime: "docker",
        port: "26100",
        httpsUrl: "http://chat.example.com",
      }).errors,
    ).not.toEqual([]);
    expect(
      buildAccessPlan({
        from: "local",
        to: "public",
        runtime: "docker",
        port: "26100",
        httpsUrl: "chat.example.com/app",
      }).errors,
    ).not.toEqual([]);
  });
});

describe("issue fields and guidance", () => {
  it("reports target input issues without a proxy peer field", () => {
    const plan = buildAccessPlan({ from: "local", to: "public", runtime: "docker", port: "0", remoteProxy: true });
    expect(plan.errors.map((error) => error.field).sort()).toEqual(["httpsUrl", "port", "remoteProxyAddress"]);
  });

  it("gives Tailnet-specific URL guidance without a scheme", () => {
    expect(getHttpsUrlGuidance("tailnet").placeholder).toBe("https://device.tailnet.ts.net:<port>");
    expect(getHttpsUrlGuidance("public").placeholder).toBe("https://chat.example.com");
  });
});

import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { runCheck } from "./check-integration-test-async-boundaries";

describe("check-integration-test-async-boundaries", () => {
  let testDir: string;
  let testSrcDir: string;

  beforeEach(() => {
    testDir = fs.mkdtempSync(path.join(os.tmpdir(), "test-integration-async-boundaries-"));
    testSrcDir = path.join(testDir, "frontend", "src");
    fs.mkdirSync(testSrcDir, { recursive: true });
  });

  afterEach(() => {
    fs.rmSync(testDir, { recursive: true, force: true });
  });

  const write = (name: string, content: string) => {
    const file = path.join(testSrcDir, name);
    fs.mkdirSync(path.dirname(file), { recursive: true });
    fs.writeFileSync(file, content);
  };

  // This lint is intentionally scoped to integration tests. Unit tests often
  // assert immediate synchronous component behavior, so broad mock/query
  // waiting rules would create noisy false positives there. The mutation mock
  // assertion rule is also limited to the auth overlay regression for now;
  // broadening it to every mutation mock requires separate false-positive review.

  it("reports direct clicks on screen.getByRole in integration tests", () => {
    write(
      "AuthProviderProtectedRoute.integration.test.tsx",
      `
it("submits", async () => {
  await user.click(screen.getByRole("button", { name: "Login and continue" }));
});
`,
    );

    const issues = runCheck(testDir);

    expect(issues).toHaveLength(1);
    expect(issues[0].message).toContain("screen.getByRole");
  });

  it("allows clicks on awaited screen.findByRole queries", () => {
    write(
      "AuthProviderProtectedRoute.integration.test.tsx",
      `
it("submits", async () => {
  await user.click(await screen.findByRole("button", { name: "Login and continue" }));
});
`,
    );

    expect(runCheck(testDir)).toHaveLength(0);
  });

  it("allows clicks scoped to an already awaited container", () => {
    write(
      "providers.integration.test.tsx",
      `
it("submits", async () => {
  const dialog = await screen.findByRole("dialog");
  await user.click(within(dialog).getByRole("button", { name: "Save" }));
});
`,
    );

    expect(runCheck(testDir)).toHaveLength(0);
  });

  it("does not check ordinary unit tests", () => {
    write(
      "AuthExpiredOverlay.test.tsx",
      `
it("submits", async () => {
  await user.click(screen.getByRole("button", { name: "Login and continue" }));
});
`,
    );

    expect(runCheck(testDir)).toHaveLength(0);
  });

  it("reports authService.login assertions outside waitFor in integration tests", () => {
    write(
      "AuthProviderProtectedRoute.integration.test.tsx",
      `
it("submits", async () => {
  await user.click(submitButton);
  expect(authService.login).toHaveBeenCalledWith({ username: "alice", password: "secret" });
});
`,
    );

    const issues = runCheck(testDir);

    expect(issues).toHaveLength(1);
    expect(issues[0].message).toContain("authService.login");
    expect(issues[0].message).toContain("waitFor");
  });

  it("allows authService.login assertions inside waitFor in integration tests", () => {
    write(
      "AuthProviderProtectedRoute.integration.test.tsx",
      `
it("submits", async () => {
  await user.click(submitButton);
  await waitFor(() => {
    expect(authService.login).toHaveBeenCalledWith({ username: "alice", password: "secret" });
  });
});
`,
    );

    expect(runCheck(testDir)).toHaveLength(0);
  });

  it("allows auth-required events raised after render without a subscription boundary", () => {
    // The auth-required marker is lifecycle state read through a snapshot-safe
    // store subscription, so post-render requireAuth() needs no awaited
    // subscription boundary anymore.
    write(
      "AuthProviderProtectedRoute.integration.test.tsx",
      `
it("shows overlay", async () => {
  renderProtectedAuthTree();
  expect(await screen.findByText("Protected Content")).toBeInTheDocument();

  await act(async () => {
    authRecoveryService.requireAuth(new Error("expired"));
  });
});
`,
    );

    expect(runCheck(testDir)).toHaveLength(0);
  });

  it("allows pre-render auth-required snapshot integration tests", () => {
    write(
      "AuthProviderProtectedRoute.integration.test.tsx",
      `
it("shows overlay for pre-mount auth-required", async () => {
  await act(async () => {
    authRecoveryService.requireAuth(new Error("expired-before-mount"));
  });

  renderProtectedAuthTree();
  expect(await screen.findByRole("dialog")).toBeInTheDocument();
});
`,
    );

    expect(runCheck(testDir)).toHaveLength(0);
  });

  it("reports integration tests that import the real authRecoveryService singleton", () => {
    write(
      "AuthProviderProtectedRoute.integration.test.tsx",
      `
import { authRecoveryService } from "@/hooks/auth/authRecoveryService";

it("shows overlay", async () => {
  authRecoveryService.requireAuth(new Error("expired-before-mount"));
});
`,
    );

    const issues = runCheck(testDir);

    expect(issues).toHaveLength(1);
    expect(issues[0].message).toContain("authRecoveryService");
    expect(issues[0].message).toContain("mock");
    expect(issues[0].message).toContain("singleton");
  });

  it("allows integration tests that mock authRecoveryService in the same file", () => {
    write(
      "AuthProviderProtectedRoute.integration.test.tsx",
      `
import { authRecoveryService } from "@/hooks/auth/authRecoveryService";

vi.mock("@/hooks/auth/authRecoveryService", () => ({
  authRecoveryService: { requireAuth: () => undefined },
}));

it("shows overlay", async () => {
  authRecoveryService.requireAuth(new Error("expired-before-mount"));
});
`,
    );

    expect(runCheck(testDir)).toHaveLength(0);
  });
});

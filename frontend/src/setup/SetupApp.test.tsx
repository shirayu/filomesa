import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { getSetupStatusSetupStatusGet, postSetupCompleteSetupCompletePost } from "@/types/setup-api/sdk.gen";
import { navigateToLogin } from "./navigation";
import { pollNormalAppReadiness } from "./readiness";
import { SetupApp } from "./SetupApp";

const claimSecret = "NoLeakToken_1234567890";

vi.mock("@/types/setup-api/sdk.gen", () => ({
  getSetupStatusSetupStatusGet: vi.fn(),
  postSetupCompleteSetupCompletePost: vi.fn(),
}));

vi.mock("./readiness", () => ({
  pollNormalAppReadiness: vi.fn(),
}));

vi.mock("./navigation", () => ({
  navigateToLogin: vi.fn(),
}));

describe("SetupApp", () => {
  beforeEach(() => {
    vi.mocked(getSetupStatusSetupStatusGet).mockResolvedValue({
      data: { installation_status: "PENDING" },
      error: undefined,
    });
    vi.mocked(postSetupCompleteSetupCompletePost).mockResolvedValue({
      data: { admin_username: "admin" },
      error: undefined,
    });
    vi.mocked(pollNormalAppReadiness).mockResolvedValue("timeout");
  });

  it("waits for normal app readiness before navigating after completion", async () => {
    vi.mocked(getSetupStatusSetupStatusGet).mockResolvedValue({
      data: { installation_status: "COMPLETED" },
      error: undefined,
    });
    vi.mocked(pollNormalAppReadiness).mockResolvedValue("ready");
    render(<SetupApp initialClaim={null} />);

    await waitFor(() => expect(pollNormalAppReadiness).toHaveBeenCalledOnce());
    await waitFor(() => expect(navigateToLogin).toHaveBeenCalledOnce());
    expect(document.body.textContent).not.toContain(claimSecret);
    expect(document.body.textContent).not.toContain("password");
  });

  it("starts readiness polling automatically after setup is already complete", async () => {
    vi.mocked(getSetupStatusSetupStatusGet).mockResolvedValue({
      data: { installation_status: "COMPLETED" },
      error: undefined,
    });
    vi.mocked(pollNormalAppReadiness).mockReturnValue(new Promise(() => {}));
    render(<SetupApp initialClaim={null} />);

    expect(await screen.findByRole("heading", { name: "Setup complete" })).toBeInTheDocument();
    expect(await screen.findByText("Waiting for the normal application to become ready...")).toBeInTheDocument();
    expect(
      screen.getByText("docker compose -p filomesa -f containers/prod/compose.yaml up -d --no-recreate app"),
    ).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Check application" })).toBeInTheDocument();
    await waitFor(() => expect(pollNormalAppReadiness).toHaveBeenCalledOnce());
  });

  it("keeps the completed handoff screen after setup service shutdown and reload", async () => {
    const user = userEvent.setup();
    vi.mocked(pollNormalAppReadiness).mockReturnValue(new Promise(() => {}));
    const firstRender = render(<SetupApp initialClaim={{ generation: 3, token: claimSecret }} />);

    await screen.findByText("Set up FiloMesa");
    await user.type(screen.getByLabelText("Username"), "admin");
    await user.type(screen.getByLabelText("Password"), "Strong1!");
    await user.type(screen.getByLabelText("Confirm password"), "Strong1!");
    await user.click(screen.getByRole("button", { name: "Create administrator" }));
    await waitFor(() => expect(postSetupCompleteSetupCompletePost).toHaveBeenCalledOnce());
    expect(await screen.findByRole("heading", { name: "Setup complete" })).toBeInTheDocument();

    firstRender.unmount();
    vi.mocked(getSetupStatusSetupStatusGet).mockRejectedValue(new Error("setup service exited"));
    render(<SetupApp initialClaim={null} />);

    expect(await screen.findByRole("heading", { name: "Setup complete" })).toBeInTheDocument();
    expect(
      screen.getByText("docker compose -p filomesa -f containers/prod/compose.yaml up -d --no-recreate app"),
    ).toBeInTheDocument();
  });

  it("allows a bounded handoff timeout to be retried", async () => {
    vi.mocked(getSetupStatusSetupStatusGet).mockResolvedValue({
      data: { installation_status: "COMPLETED" },
      error: undefined,
    });
    vi.mocked(pollNormalAppReadiness).mockResolvedValueOnce("timeout").mockResolvedValueOnce("ready");
    render(<SetupApp initialClaim={null} />);

    const checkApplication = await screen.findByRole("button", { name: "Check application" });
    await userEvent.setup().click(checkApplication);
    await waitFor(() => expect(pollNormalAppReadiness).toHaveBeenCalledTimes(2));
    await waitFor(() => expect(navigateToLogin).toHaveBeenCalledOnce());
  });

  it("aborts the readiness poll when the setup app unmounts", async () => {
    vi.mocked(getSetupStatusSetupStatusGet).mockResolvedValue({
      data: { installation_status: "COMPLETED" },
      error: undefined,
    });
    vi.mocked(pollNormalAppReadiness).mockReturnValue(new Promise(() => {}));
    const { unmount } = render(<SetupApp initialClaim={null} />);

    await waitFor(() => expect(pollNormalAppReadiness).toHaveBeenCalledOnce());
    const signal = vi.mocked(pollNormalAppReadiness).mock.calls[0]?.[0]?.signal;
    expect(signal).toBeDefined();

    unmount();

    expect(signal?.aborted).toBe(true);
  });

  it("submits the generated setup request with a fragment claim kept in memory", async () => {
    const user = userEvent.setup();
    render(<SetupApp initialClaim={{ generation: 3, token: claimSecret }} />);

    await screen.findByText("Set up FiloMesa");
    await user.type(screen.getByLabelText("Username"), "admin");
    await user.type(screen.getByLabelText("Email"), "admin@example.com");
    await user.type(screen.getByLabelText("Password"), "Strong1!");
    await user.type(screen.getByLabelText("Confirm password"), "Strong1!");
    await user.click(screen.getByRole("button", { name: "Create administrator" }));

    await waitFor(() => expect(postSetupCompleteSetupCompletePost).toHaveBeenCalledOnce());
    expect(postSetupCompleteSetupCompletePost).toHaveBeenCalledWith({
      client: expect.anything(),
      body: {
        claim_generation: 3,
        claim_token: claimSecret,
        admin_username: "admin",
        admin_email: "admin@example.com",
        admin_password: "Strong1!",
      },
    });
    expect(window.location.search).not.toContain(claimSecret);
  });

  it("accepts the single-line CLI claim in the claim code field", async () => {
    const user = userEvent.setup();
    render(<SetupApp initialClaim={null} />);

    await screen.findByText("Set up FiloMesa");
    await user.type(screen.getByLabelText("Claim code"), `3:${claimSecret}`);
    await user.type(screen.getByLabelText("Username"), "admin");
    await user.type(screen.getByLabelText("Password"), "Strong1!");
    await user.type(screen.getByLabelText("Confirm password"), "Strong1!");
    await user.click(screen.getByRole("button", { name: "Create administrator" }));

    await waitFor(() => expect(postSetupCompleteSetupCompletePost).toHaveBeenCalledOnce());
    expect(postSetupCompleteSetupCompletePost).toHaveBeenCalledWith({
      client: expect.anything(),
      body: {
        claim_generation: 3,
        claim_token: claimSecret,
        admin_username: "admin",
        admin_email: undefined,
        admin_password: "Strong1!",
      },
    });
  });

  it("shows password mismatch feedback before submission", async () => {
    const user = userEvent.setup();
    render(<SetupApp initialClaim={null} />);

    await screen.findByText("Set up FiloMesa");
    await user.type(screen.getByLabelText("Password"), "Strong1!");
    await user.type(screen.getByLabelText("Confirm password"), "Different1!");

    expect(screen.getByText("Passwords do not match")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Create administrator" })).toBeDisabled();
    expect(postSetupCompleteSetupCompletePost).not.toHaveBeenCalled();
  });

  it("explains field ownership and displays the shared password requirements", async () => {
    render(<SetupApp initialClaim={null} />);

    await screen.findByText("Set up FiloMesa");
    expect(screen.getByRole("heading", { name: "Operator claim" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Administrator account" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Create administrator" })).toBeDisabled();
    expect(screen.getAllByText("*")).toHaveLength(4);
    expect(screen.queryByText("Optional")).not.toBeInTheDocument();
    expect(screen.queryByText("Choose the username for the first administrator.")).not.toBeInTheDocument();
    expect(screen.queryByText("Create the first administrator to finish installation.")).not.toBeInTheDocument();
    expect(screen.getByText("Password requirements")).toBeInTheDocument();
    expect(screen.getByText("8 to 128 characters")).toBeInTheDocument();
  });

  it("disables the form after the first submit while the request is pending", async () => {
    const user = userEvent.setup();
    vi.mocked(postSetupCompleteSetupCompletePost).mockReturnValue(
      new Promise<{ data: { admin_username: string }; error: undefined }>(() => {}),
    );
    render(<SetupApp initialClaim={{ generation: 3, token: claimSecret }} />);

    await screen.findByText("Set up FiloMesa");
    await user.type(screen.getByLabelText("Username"), "admin");
    await user.type(screen.getByLabelText("Password"), "Strong1!");
    await user.type(screen.getByLabelText("Confirm password"), "Strong1!");
    const submit = screen.getByRole("button", { name: "Create administrator" });
    await user.click(submit);

    await waitFor(() => expect(postSetupCompleteSetupCompletePost).toHaveBeenCalledOnce());
    expect(screen.getByText("Creating administrator...")).toBeInTheDocument();
  });

  it("renders a safe error without exposing the rejected error details", async () => {
    const user = userEvent.setup();
    vi.mocked(postSetupCompleteSetupCompletePost).mockRejectedValue(new Error("claim-secret-password"));
    render(<SetupApp initialClaim={{ generation: 3, token: claimSecret }} />);

    await screen.findByText("Set up FiloMesa");
    await user.type(screen.getByLabelText("Username"), "admin");
    await user.type(screen.getByLabelText("Password"), "Strong1!");
    await user.type(screen.getByLabelText("Confirm password"), "Strong1!");
    await user.click(screen.getByRole("button", { name: "Create administrator" }));

    expect(
      await screen.findByText(
        "The setup claim was rejected or setup has already completed. Try again with a fresh claim.",
      ),
    ).toBeInTheDocument();
    expect(document.body.textContent).not.toContain("claim-secret-password");
  });

  it("shows the safe detail returned by the setup API", async () => {
    const user = userEvent.setup();
    vi.mocked(postSetupCompleteSetupCompletePost).mockRejectedValue({
      detail: "The administrator password must contain a special character.",
      error_id: "11111111-1111-4111-8111-111111111111",
      error_code: "error.setup.claimRejected",
      category: "setup",
      workflow_error_policy: null,
    });
    render(<SetupApp initialClaim={{ generation: 3, token: claimSecret }} />);

    await screen.findByText("Set up FiloMesa");
    await user.type(screen.getByLabelText("Username"), "admin");
    await user.type(screen.getByLabelText("Password"), "Strong1!");
    await user.type(screen.getByLabelText("Confirm password"), "Strong1!");
    await user.click(screen.getByRole("button", { name: "Create administrator" }));

    expect(await screen.findByText("The administrator password must contain a special character.")).toBeInTheDocument();
    expect(document.body.textContent).not.toContain("claim-secret-password");
  });

  it("shows recovery and log commands when the setup service is unavailable", async () => {
    vi.mocked(getSetupStatusSetupStatusGet).mockRejectedValue(new Error("connection refused"));
    render(<SetupApp initialClaim={null} />);

    expect(await screen.findByRole("heading", { name: "Deployment needs attention" })).toBeInTheDocument();
    expect(
      screen.getByText(
        "The setup service or normal application is not reachable. Check the service status and logs, then retry this page.",
      ),
    ).toBeInTheDocument();
    expect(
      screen.getByText(
        "docker compose -p filomesa -f containers/prod/compose.yaml logs --tail=100 setup-web app phase-gateway",
      ),
    ).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Refresh" })).toBeInTheDocument();
  });
});

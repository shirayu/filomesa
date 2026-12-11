import { beforeEach, describe, expect, it, vi } from "vitest";
import { consumeSetupClaimFromLocation, parseSetupClaimCode } from "./claim";

describe("parseSetupClaimCode", () => {
  it("parses the single-line CLI claim format", () => {
    expect(parseSetupClaimCode("1:e2Bsbez1ZSoZ_mTMcdGOIg")).toEqual({
      generation: 1,
      token: "e2Bsbez1ZSoZ_mTMcdGOIg",
    });
  });
});

describe("consumeSetupClaimFromLocation", () => {
  beforeEach(() => {
    window.history.replaceState(null, "", "/#code=7.token-value");
  });

  it("reads a combined fragment claim and removes it before rendering", () => {
    const replaceState = vi.spyOn(window.history, "replaceState");

    expect(consumeSetupClaimFromLocation()).toEqual({ generation: 7, token: "token-value" });
    expect(window.location.hash).toBe("");
    expect(replaceState).toHaveBeenCalledWith(null, document.title, "/");
  });

  it("accepts the CLI's separate generation and code fragment form", () => {
    window.history.replaceState(null, "", "/?source=operator#code=token-value&generation=8");

    expect(consumeSetupClaimFromLocation()).toEqual({ generation: 8, token: "token-value" });
    expect(window.location.href).toBe(`${window.location.origin}/?source=operator`);
  });

  it("does not create a claim from unrelated fragments", () => {
    window.history.replaceState(null, "", "/#section=setup");

    expect(consumeSetupClaimFromLocation()).toBeNull();
    expect(window.location.hash).toBe("");
  });

  it("keeps the setup entry usable when the claim has an invalid percent escape", () => {
    window.history.replaceState(null, "", "/#code=%");

    let claim: ReturnType<typeof consumeSetupClaimFromLocation>;
    expect(() => {
      claim = consumeSetupClaimFromLocation();
    }).not.toThrow();
    expect(claim!).toBeNull();
    expect(window.location.hash).toBe("");
  });

  it("removes the claim without persisting or logging its secret value", () => {
    window.localStorage.clear();
    window.sessionStorage.clear();
    const loggers = [
      vi.spyOn(console, "debug").mockImplementation(() => undefined),
      vi.spyOn(console, "info").mockImplementation(() => undefined),
      vi.spyOn(console, "log").mockImplementation(() => undefined),
      vi.spyOn(console, "warn").mockImplementation(() => undefined),
      vi.spyOn(console, "error").mockImplementation(() => undefined),
    ];
    window.history.replaceState(null, "", "/#code=7.claim-secret");

    expect(consumeSetupClaimFromLocation()).toEqual({ generation: 7, token: "claim-secret" });
    expect(window.location.hash).toBe("");
    expect(window.history.state).toBeNull();
    expect(window.localStorage.length).toBe(0);
    expect(window.sessionStorage.length).toBe(0);
    for (const logger of loggers) {
      expect(logger).not.toHaveBeenCalledWith(expect.stringContaining("claim-secret"));
    }
  });
});

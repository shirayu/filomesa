import { describe, expect, it } from "vitest";
import {
  GET_STARTED_URL_KEYS,
  NETWORK_ACCESS_URL_KEYS,
  normalizeNetworkAccessSelection,
  readUrlState,
  writeUrlState,
} from "./url-state";

const GS_DEFAULTS = { "host-os": "linux", "container-runtime": "docker", "access-mode": "local" };
const NA_DEFAULTS = { "current-access": "", "target-access": "", "container-runtime": "" };

describe("readUrlState", () => {
  it("restores valid Get started values", () => {
    const url = new URL(
      "https://example.test/docs/get-started?setup-os=macos&setup-runtime=podman&setup-access=tailnet#setup",
    );
    expect(readUrlState(url, GET_STARTED_URL_KEYS, GS_DEFAULTS)).toEqual({
      selection: { "host-os": "macos", "container-runtime": "podman", "access-mode": "tailnet" },
      restored: true,
    });
  });

  it("falls back per key when a value is invalid", () => {
    const url = new URL("https://example.test/docs/get-started?setup-os=beos&setup-runtime=podman&setup-access=");
    expect(readUrlState(url, GET_STARTED_URL_KEYS, GS_DEFAULTS)).toEqual({
      selection: { "host-os": "linux", "container-runtime": "podman", "access-mode": "local" },
      restored: true,
    });
  });

  it("reports nothing restored when there is no query", () => {
    const url = new URL("https://example.test/docs/get-started#setup");
    expect(readUrlState(url, GET_STARTED_URL_KEYS, GS_DEFAULTS)).toEqual({ selection: GS_DEFAULTS, restored: false });
  });

  it("ignores keys owned by another page", () => {
    const url = new URL("https://example.test/docs/network-access?setup-os=macos&access-from=public");
    expect(readUrlState(url, NETWORK_ACCESS_URL_KEYS, NA_DEFAULTS).selection).toEqual({
      "current-access": "public",
      "target-access": "",
      "container-runtime": "",
    });
    expect(readUrlState(url, GET_STARTED_URL_KEYS, GS_DEFAULTS).selection["host-os"]).toBe("macos");
  });
});

describe("normalizeNetworkAccessSelection", () => {
  it("unselects the new method when it equals the current method", () => {
    const url = new URL(
      "https://example.test/docs/network-access?access-from=tailnet&access-to=tailnet&access-runtime=docker",
    );
    const { selection } = readUrlState(url, NETWORK_ACCESS_URL_KEYS, NA_DEFAULTS);
    expect(normalizeNetworkAccessSelection(selection)).toEqual({
      "current-access": "tailnet",
      "target-access": "",
      "container-runtime": "docker",
    });
  });

  it("keeps different methods", () => {
    const selection = { "current-access": "local", "target-access": "public", "container-runtime": "" };
    expect(normalizeNetworkAccessSelection(selection)).toEqual(selection);
  });
});

describe("writeUrlState", () => {
  it("writes every selected key and keeps hash and unrelated query", () => {
    const url = new URL("https://example.test/docs/get-started?utm=1#daily-operations");
    expect(
      writeUrlState(url, GET_STARTED_URL_KEYS, {
        "host-os": "windows",
        "container-runtime": "docker",
        "access-mode": "public",
      }),
    ).toBe(
      "https://example.test/docs/get-started?utm=1&setup-os=windows&setup-runtime=docker&setup-access=public#daily-operations",
    );
  });

  it("replaces existing owned values in place", () => {
    const url = new URL("https://example.test/docs/get-started?setup-os=linux&x=2");
    expect(
      writeUrlState(url, GET_STARTED_URL_KEYS, {
        "host-os": "macos",
        "container-runtime": "docker",
        "access-mode": "local",
      }),
    ).toBe("https://example.test/docs/get-started?setup-os=macos&x=2&setup-runtime=docker&setup-access=local");
  });

  it("removes unselected owned keys and keeps foreign keys", () => {
    const url = new URL(
      "https://example.test/docs/network-access?access-from=local&access-to=public&access-runtime=podman&setup-os=macos#top",
    );
    expect(
      writeUrlState(url, NETWORK_ACCESS_URL_KEYS, {
        "current-access": "local",
        "target-access": "",
        "container-runtime": "",
      }),
    ).toBe("https://example.test/docs/network-access?access-from=local&setup-os=macos#top");
  });

  it("drops the whole query when nothing is selected", () => {
    const url = new URL("https://example.test/docs/network-access?access-from=local");
    expect(writeUrlState(url, NETWORK_ACCESS_URL_KEYS, NA_DEFAULTS)).toBe("https://example.test/docs/network-access");
  });
});

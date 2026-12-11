import { describe, expect, it } from "vitest";
import { buildSiteMeta, OG_IMAGE_PATH } from "./site-meta";

const SITE = new URL("https://filomesa.shirayu.net");

describe("buildSiteMeta", () => {
  it("builds absolute og:url, canonical and og:image from the site origin", () => {
    const meta = buildSiteMeta({
      site: SITE,
      pathname: "/docs/get-started/",
      title: "Get started - FiloMesa",
      description: "Install FiloMesa.",
    });
    expect(meta).toEqual({
      title: "Get started - FiloMesa",
      description: "Install FiloMesa.",
      url: "https://filomesa.shirayu.net/docs/get-started/",
      image: "https://filomesa.shirayu.net/og.png",
    });
  });

  it("maps the root path to the site root", () => {
    const meta = buildSiteMeta({ site: SITE, pathname: "/", title: "t", description: "d" });
    expect(meta.url).toBe("https://filomesa.shirayu.net/");
  });

  it("serves the OGP image from the public root", () => {
    expect(OG_IMAGE_PATH).toBe("/og.png");
  });
});

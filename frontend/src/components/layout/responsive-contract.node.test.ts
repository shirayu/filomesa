import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { describe, expect, it } from "vitest";
import { buttonVariants } from "@/components/ui/button";
import { BREAKPOINTS, MEDIA_QUERIES } from "@/constants/breakpoints";

const indexHtml = readFileSync(resolve(process.cwd(), "frontend/index.html"), "utf8");
const indexCss = readFileSync(resolve(process.cwd(), "frontend/src/index.css"), "utf8");

describe("responsive layout contract", () => {
  it("declares the cover viewport independently of the runtime CSS", () => {
    expect(indexHtml).toContain('name="viewport"');
    expect(indexHtml).toContain("viewport-fit=cover");
  });

  it("keeps JavaScript breakpoints aligned with the responsive policy", () => {
    expect(BREAKPOINTS).toEqual({ sm: 640, md: 768, lg: 1024 });
    expect(MEDIA_QUERIES).toEqual({
      sm: "(min-width: 640px)",
      md: "(min-width: 768px)",
      lg: "(min-width: 1024px)",
    });
  });

  it("provides viewport fallback, dynamic viewport, and safe-area tokens", () => {
    expect(indexCss).toContain("--app-viewport-height: 100vh");
    expect(indexCss).toContain("--app-viewport-height: 100dvh");
    expect(indexCss).toContain("env(safe-area-inset-top, 0px)");
    expect(indexCss).toContain("env(safe-area-inset-bottom, 0px)");
  });

  it("exposes a touch hit-area variant separately from the button size", () => {
    expect(buttonVariants({ size: "icon-sm", hitArea: "touch" })).toContain("touch-target");
    expect(buttonVariants({ size: "icon-sm", hitArea: "touch" })).toContain("size-8");
  });

  it("provides a safe-area-aware modal viewport utility", () => {
    expect(indexCss).toContain("@utility modal-viewport");
    expect(indexCss).toContain("--modal-viewport-height: min(var(--app-viewport-height), 100svh)");
    expect(indexCss).toContain("--safe-area-inset-top");
    expect(indexCss).toContain("--safe-area-inset-bottom");
  });
});

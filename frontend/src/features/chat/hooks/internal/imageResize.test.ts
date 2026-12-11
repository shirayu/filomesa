import { beforeEach, describe, expect, it, vi } from "vitest";
import { parseByteSize } from "@/types/semantic-types.gen";
import { resizeImageIfNeeded } from "./imageResize";

const mockImageNaturalWidth = 1200;
const mockImageNaturalHeight = 800;

class MockImage {
  onload: () => void = () => {};
  onerror: () => void = () => {};
  private value = "";

  get naturalWidth() {
    return mockImageNaturalWidth;
  }

  get naturalHeight() {
    return mockImageNaturalHeight;
  }

  get src() {
    return this.value;
  }

  set src(nextValue: string) {
    this.value = nextValue;
    setTimeout(() => this.onload(), 0);
  }
}

describe("resizeImageIfNeeded", () => {
  let createdCanvas: HTMLCanvasElement | null = null;

  beforeEach(() => {
    vi.clearAllMocks();
    createdCanvas = null;
    vi.stubGlobal("Image", MockImage);
    window.URL.createObjectURL = vi.fn().mockReturnValue("blob:mock-url");
    window.URL.revokeObjectURL = vi.fn();
    const originalCreateElement = document.createElement.bind(document);
    vi.spyOn(document, "createElement").mockImplementation((tagName, options) => {
      const element = originalCreateElement(tagName, options);
      if (tagName === "canvas") {
        if (element instanceof HTMLCanvasElement) createdCanvas = element;
      }
      return element;
    });
    const context: CanvasRenderingContext2D = Object.create(Object.prototype);
    context.drawImage = vi.fn();
    HTMLCanvasElement.prototype.getContext = vi.fn().mockReturnValue(context);
  });

  it("uses the supplied strategy for resize threshold, canvas size, and AVIF quality ratio", async () => {
    const toBlob = vi.fn((callback: BlobCallback, _type?: string, _quality?: unknown) => {
      callback(new Blob(["resized"], { type: "image/avif" }));
    });
    HTMLCanvasElement.prototype.toBlob = toBlob;
    const file = new File(["large-image"], "large.png", { type: "image/png" });

    const result = await resizeImageIfNeeded(file, {
      maxSidePx: 600,
      maxBytes: parseByteSize(10_000_000),
      avifQualityRatio: 0.72,
    });

    expect(result).not.toBe(file);
    expect(toBlob).toHaveBeenCalledWith(expect.any(Function), "image/avif", 0.72);
    expect(createdCanvas?.width).toBe(600);
    expect(createdCanvas?.height).toBe(400);
  });

  it("returns the original file when the supplied strategy does not require resize", async () => {
    const toBlob = vi.fn();
    HTMLCanvasElement.prototype.toBlob = toBlob;
    const file = new File(["small-image"], "small.png", { type: "image/png" });

    const result = await resizeImageIfNeeded(file, {
      maxSidePx: 2048,
      maxBytes: parseByteSize(10_000_000),
      avifQualityRatio: 0.72,
    });

    expect(result).toBe(file);
    expect(toBlob).not.toHaveBeenCalled();
  });

  it("cancels image decoding and ignores a late load callback", async () => {
    const lateLoad: { current?: () => void } = {};
    class DeferredImage {
      onload: (() => void) | null = null;
      onerror: (() => void) | null = null;
      naturalWidth = mockImageNaturalWidth;
      naturalHeight = mockImageNaturalHeight;
      set src(_value: string) {
        lateLoad.current = () => this.onload?.();
      }
    }
    vi.stubGlobal("Image", DeferredImage);
    const toBlob = vi.fn();
    HTMLCanvasElement.prototype.toBlob = toBlob;
    const file = new File(["large-image"], "cancel.png", { type: "image/png" });
    const controller = new AbortController();

    const preparation = resizeImageIfNeeded(
      file,
      {
        maxSidePx: 600,
        maxBytes: parseByteSize(10_000_000),
        avifQualityRatio: 0.72,
      },
      controller.signal,
    );
    controller.abort();

    await expect(preparation).rejects.toMatchObject({ name: "AbortError" });
    lateLoad.current?.();

    expect(toBlob).not.toHaveBeenCalled();
    expect(URL.revokeObjectURL).toHaveBeenCalledOnce();
  });
});

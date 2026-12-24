import { useEffect } from "react";
import type { useComposerDirty } from "@/hooks/useComposerDirty";

/** Publishes the composer draft's dirtiness to the owning context, and clears it on unmount. */
export const useComposerDirtyPublication = (
  setDirty: ReturnType<typeof useComposerDirty>["setDirty"],
  hasText: boolean,
  hasImages: boolean,
): void => {
  useEffect(() => {
    // biome-ignore lint/nursery/useReactCompiler: publishes composer dirtiness to the owning context
    setDirty({ hasText, hasImages });
  }, [hasText, hasImages, setDirty]);
  useEffect(() => {
    return () => {
      setDirty({ hasText: false, hasImages: false });
    };
  }, [setDirty]);
};

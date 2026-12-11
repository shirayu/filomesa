import type { ModelCapabilities } from "@/types/api/types.gen";

export const buildTitleGenerationOptions = (
  titleGenerationMediaEnabled: boolean | undefined,
  modelCapabilities: ModelCapabilities | undefined,
) => ({
  ...(titleGenerationMediaEnabled ? { titleGenerationMediaEnabled: true } : {}),
  ...(modelCapabilities ? { modelCapabilities } : {}),
});

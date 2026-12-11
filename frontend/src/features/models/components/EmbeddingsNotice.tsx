import { ModelCapabilityDisplay } from "@/components/ModelCapabilityDisplay";

export const EmbeddingsNotice = ({ t }: { t: (key: string) => string }) => (
  <>
    <ModelCapabilityDisplay capability="embeddings" support="supported" t={t} showSupportedMark />
    <span className="text-xs text-muted-foreground">{t("models.details.embeddingsNotice")}</span>
  </>
);

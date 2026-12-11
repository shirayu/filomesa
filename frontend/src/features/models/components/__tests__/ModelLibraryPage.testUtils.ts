import { trustedModelAnnotationKey, trustedModelMatchKey, trustedWireModelId } from "@/types/semantic-types.gen";
import type { ModelCatalogViewModel } from "../../hooks/useModelCatalog";

type ModelLabelId = ModelCatalogViewModel["labelDefinitions"][number]["label_id"];
type ModelLabelGroupId = ModelCatalogViewModel["labelDefinitions"][number]["group_id"];
type ProviderId = ModelCatalogViewModel["partialErrors"][number]["provider_id"];

export const createDefaultModelCatalogViewModel = ({
  fastLabelId,
  brokenProviderId,
  openaiProviderId,
  groupId,
}: {
  fastLabelId: ModelLabelId;
  brokenProviderId: ProviderId;
  openaiProviderId: ProviderId;
  groupId: ModelLabelGroupId;
}): ModelCatalogViewModel => ({
  labelDefinitions: [{ label_id: fastLabelId, name: "Fast", icon: "F", group_id: groupId }],
  labelGroupDefinitions: groupId ? [{ group_id: groupId, name: "Speed", color: "#2563eb" }] : [],
  partialErrors: [{ provider_id: brokenProviderId, message: "Provider unavailable" }],
  annotationMergeCandidates: [],
  items: [
    {
      canonicalModelKey: trustedModelAnnotationKey("mk1:daily:aaaaaaaaaaaa"),
      modelMatchKey: trustedModelMatchKey("mm1:daily"),
      displayName: "daily",
      available: true,
      annotation: {
        alias: "Daily",
        notes: "Use for coding",
        label_ids: [fastLabelId],
        favorite: true,
      },
      labels: [{ label_id: fastLabelId, name: "Fast", icon: "F", group_id: groupId }],
      providerAppearances: [
        {
          provider_id: openaiProviderId,
          provider_name: "OpenAI",
          wire_model_id: trustedWireModelId("openai/daily"),
          provider_local_id: "daily",
          available: true,
          running: true,
          model_match_key: trustedModelMatchKey("mm1:daily"),
        },
      ],
      providerNames: ["OpenAI"],
      source: {
        canonical_model_key: trustedModelAnnotationKey("mk1:daily:aaaaaaaaaaaa"),
        model_match_key: trustedModelMatchKey("mm1:daily"),
        display_name: "daily",
        available: true,
        provider_appearances: [
          {
            provider_id: openaiProviderId,
            provider_name: "OpenAI",
            wire_model_id: trustedWireModelId("openai/daily"),
            provider_local_id: "daily",
            available: true,
            running: true,
            model_match_key: trustedModelMatchKey("mm1:daily"),
          },
        ],
      },
    },
  ],
});

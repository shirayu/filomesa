import { zApiKeyCreateRequest } from "@/types/api/zod.gen";

export const createApiKeySchema = zApiKeyCreateRequest.extend({
  name: zApiKeyCreateRequest.shape.name.min(1, "API key name is required"),
});

import { generatePath } from "react-router";
import type { ProviderId } from "@/types/semantic-types.gen";
import { ROUTES } from "./routes.gen";

export type ProviderDetailsBackRoute = typeof ROUTES.ADMIN_PROVIDERS | typeof ROUTES.MODELS_ROOT;

export type ProviderDetailsNavigationState = {
  backRoute: ProviderDetailsBackRoute;
};

export const getProviderDetailsPath = (providerId: ProviderId): string =>
  generatePath(ROUTES.PROVIDER_DETAILS, { providerId });

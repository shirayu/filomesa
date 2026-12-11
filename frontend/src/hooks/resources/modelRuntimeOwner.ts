import { v4 as uuidv4 } from "uuid";
import type { WireModelId } from "@/types/semantic-types.gen";

export const createRuntimeOwnerId = (): string => uuidv4();
export type LeaseIntentMap = Map<WireModelId, number>;

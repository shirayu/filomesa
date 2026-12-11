import type { ErrorResponse } from "@/types/api/types.gen";
import { zErrorResponse } from "@/types/api/zod.gen";

/** Parse an untrusted API payload using the generated ErrorResponse schema. */
export const parseErrorResponse = (value: unknown): ErrorResponse | null => {
  const result = zErrorResponse.safeParse(value);
  return result.success ? result.data : null;
};

export const isErrorResponse = (value: unknown): value is ErrorResponse => parseErrorResponse(value) !== null;

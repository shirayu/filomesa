/**
 * Construct an intentionally malformed fixture at a serialization boundary.
 *
 * This helper is reserved for negative tests that verify runtime handling of
 * payloads which cannot be represented by the generated TypeScript contract.
 */
export const createInvalidPayload = <T>(value: unknown): T => JSON.parse(JSON.stringify(value));

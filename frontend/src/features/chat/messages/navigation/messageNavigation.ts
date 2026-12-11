/**
 * Single owner of the "1-based position within the currently displayed message list" contract.
 * Message headers and the outline must go through this function instead of reimplementing
 * `index + 1`.
 */
export const getMessagePosition = (index: number): number => index + 1;

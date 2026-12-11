/**
 * UI-only sentinel values for the model library label group controls.
 *
 * Radix Select items require non-empty string values, so "no group" and
 * "create a new group" selections cannot be represented as `null` or a real
 * `ModelLabelGroupId` while bound to a Select. Real group IDs carry the
 * `mlg_` prefix (see `createLabelGroupId` in modelLibraryLabelHelpers), so
 * these dunder sentinels can never collide with a persisted group ID.
 *
 * This module is the single owner of the literals; consumers must import
 * from here instead of redefining them.
 */
export const GROUP_SENTINELS = {
  /** Select value meaning "the label belongs to no group"; maps to `groupId: null`. */
  unassignedGroup: "__unassigned_group__",
  /** Select value meaning "create a new group inline" (label edit dialog only). */
  newGroup: "__new_group__",
  /** Row-grouping key for the ungrouped section of the label table. */
  ungroupedRowKey: "__ungrouped__",
} as const;

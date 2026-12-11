export const isProjectionRevisionAccepted = (
  responseRevision: number | undefined,
  knownRevision: number | undefined,
  latestMutation: number,
  requestGeneration: number,
): boolean =>
  (responseRevision === undefined || knownRevision === undefined || responseRevision >= knownRevision) &&
  latestMutation <= requestGeneration;
